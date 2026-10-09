"""Fail-closed PostgreSQL BudgetGuard. This module never calls a provider."""

from __future__ import annotations

import json
import time
from calendar import monthrange
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import case, delete, func, or_, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from ...config import BUDGET_PROJECT_ID, Settings
from ..access.service import ResourceNotFound, authorize_course
from ..identity.models import RoleAssignment, Subject
from .models import (
    BudgetDailyLimit,
    BudgetPeriod,
    BudgetProjectState,
    ExternalProcessingConsent,
    PriceSnapshot,
    UsageEntry,
    UsageReservation,
)
from .schemas import BudgetSnapshot, CostRequest, DispatchGrant, ReservationView

MOSCOW = ZoneInfo("Europe/Moscow")
MONTHLY_HARD_CAP_KOP = 100_000
OPERATIONAL_STOP_KOP = 90_000
WARNING_THRESHOLD_KOP = 80_000
LIVE_EVALUATION_CAP_KOP = 5_000
MAX_PAID_SLOTS = 2
MAX_REQUEST_KOP = 200
MAX_SERIALIZABLE_ATTEMPTS = 5
LOCK_HASH_SEED = 6_401_202_610
ACTIVE_STATES = ("reserved", "dispatching", "unknown")
UNKNOWN_REASONS = {
    "timeout",
    "missing_usage",
    "crash_recovery",
    "cancelled_after_dispatch",
    "provider_error_ambiguous",
    "billing_month_unverified",
}


class BudgetDenied(RuntimeError):
    """A stable, content-free denial code suitable for a caller or audit event."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class BudgetConflict(RuntimeError):
    """An idempotency key or provider settlement conflicts with prior evidence."""


class BudgetDatabaseUnavailable(RuntimeError):
    """The bounded serializable retry policy was exhausted."""


def _now(value: datetime | None) -> datetime:
    result = value or datetime.now(UTC)
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError("BudgetGuard timestamps must include a timezone")
    return result.astimezone(UTC)


def moscow_period_start(value: datetime) -> date:
    """Return the ledger month using the contract's Europe/Moscow calendar."""
    return value.astimezone(MOSCOW).date().replace(day=1)


def _local_day(value: datetime) -> date:
    return value.astimezone(MOSCOW).date()


def _at_month_boundary(value: datetime) -> bool:
    local = value.astimezone(MOSCOW)
    if local.month == 12:
        next_month = datetime(local.year + 1, 1, 1, tzinfo=MOSCOW)
    else:
        next_month = datetime(local.year, local.month + 1, 1, tzinfo=MOSCOW)
    return (next_month - local).total_seconds() <= 60


def _is_retryable_database_error(error: DBAPIError) -> bool:
    original = error.orig
    state = getattr(original, "sqlstate", None) or getattr(original, "pgcode", None)
    return state in {"40001", "40P01"}


def _run_project_transaction[T](
    engine: Engine,
    project_id: UUID,
    operation: Callable[[Session], T],
) -> T:
    """Serialize a project across periods, then run one bounded serializable transaction.

    The session-level advisory lock is acquired and committed before the serializable
    transaction starts. A waiter therefore takes its PostgreSQL snapshot only after
    the previous project operation commits, avoiding stale snapshots behind the lock.
    Database serialization retries are local and never repeat provider requests.
    """
    lock_key = str(project_id)
    with engine.connect() as connection:
        connection.execute(
            text("SELECT pg_advisory_lock(hashtextextended(:project_id, :seed))"),
            {"project_id": lock_key, "seed": LOCK_HASH_SEED},
        )
        connection.commit()
        try:
            for attempt in range(MAX_SERIALIZABLE_ATTEMPTS):
                session = Session(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="control_fully",
                )
                try:
                    session.execute(text("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE"))
                    result = operation(session)
                    session.flush()
                    session.commit()
                    return result
                except DBAPIError as exc:
                    session.rollback()
                    if not _is_retryable_database_error(exc):
                        raise
                    if attempt + 1 >= MAX_SERIALIZABLE_ATTEMPTS:
                        raise BudgetDatabaseUnavailable(
                            "budget transaction could not be serialized"
                        ) from None
                    time.sleep(0.01 * (attempt + 1))
                except Exception:
                    session.rollback()
                    raise
                finally:
                    session.close()
            raise BudgetDatabaseUnavailable("budget transaction retry limit reached")
        finally:
            try:
                connection.execute(
                    text("SELECT pg_advisory_unlock(hashtextextended(:project_id, :seed))"),
                    {"project_id": lock_key, "seed": LOCK_HASH_SEED},
                )
                connection.commit()
            except DBAPIError:
                connection.invalidate()


def _project_state(session: Session, project_id: UUID) -> BudgetProjectState:
    state = session.scalar(
        select(BudgetProjectState)
        .where(BudgetProjectState.project_id == project_id)
        .with_for_update()
    )
    if state is None:
        state = BudgetProjectState(project_id=project_id)
        session.add(state)
        session.flush()
    return state


def _period(session: Session, project_id: UUID, period_start: date) -> BudgetPeriod:
    period = session.get(BudgetPeriod, (project_id, period_start))
    if period is None:
        period = BudgetPeriod(project_id=project_id, period_start=period_start)
        session.add(period)
        session.flush()
    return period


def _unknown_count(session: Session, project_id: UUID) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(UsageReservation)
            .where(
                UsageReservation.project_id == project_id,
                UsageReservation.state == "unknown",
            )
        )
        or 0
    )


def _active_slots(session: Session, project_id: UUID) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(UsageReservation)
            .where(
                UsageReservation.project_id == project_id,
                UsageReservation.state.in_(ACTIVE_STATES),
            )
        )
        or 0
    )


def _is_frozen(session: Session, state: BudgetProjectState, project_id: UUID) -> bool:
    return bool(
        state.ledger_verified_at is None
        or state.manual_frozen
        or state.emergency_frozen
        or _unknown_count(session, project_id) > 0
    )


def _reservation_view(value: UsageReservation) -> ReservationView:
    return ReservationView(
        reservation_id=value.id,
        project_id=value.project_id,
        state=value.state,
        reserve_kop=value.reserve_kop,
        actual_kop=value.actual_kop,
        deadline_at=value.deadline_at,
        provider_request_id=value.provider_request_id,
        billing_period_start=value.billing_period_start,
    )


def _dispatch_grant(value: UsageReservation, snapshot: PriceSnapshot) -> DispatchGrant:
    if value.state != "dispatching":
        raise ValueError("only a persisted dispatching reservation grants provider access")
    return DispatchGrant(
        reservation_id=value.id,
        project_id=value.project_id,
        actor_id=value.actor_id,
        course_id=value.course_id,
        environment=value.environment,
        purpose=value.purpose,
        provider_id=value.provider_id,
        model_id=value.model_id,
        price_snapshot_id=value.price_snapshot_id,
        input_token_upper_bound=value.input_token_upper_bound,
        max_output_tokens=value.max_output_tokens,
        max_reasoning_tokens=value.max_reasoning_tokens,
        reserve_kop=value.reserve_kop,
        consent_id=value.consent_id,
        deadline_at=value.deadline_at,
        state="dispatching",
        currency=snapshot.currency,
        input_rub_per_million=snapshot.input_rub_per_million,
        output_rub_per_million=snapshot.output_rub_per_million,
        reasoning_rub_per_million=snapshot.reasoning_rub_per_million,
        reasoning_in_output=snapshot.reasoning_in_output,
        tokenizer_id=snapshot.tokenizer_id,
        verified_by=snapshot.verified_by,
        verified_at=snapshot.verified_at,
        expires_at=snapshot.expires_at,
    )


def _request_matches(value: UsageReservation, request: CostRequest) -> bool:
    return all(
        (
            value.project_id == request.project_id,
            value.actor_id == request.actor_id,
            value.course_id == request.course_id,
            value.environment == request.environment,
            value.purpose == request.purpose,
            value.provider_id == request.provider_id,
            value.model_id == request.model_id,
            value.price_snapshot_id == request.price_snapshot_id,
            value.input_token_upper_bound == request.input_token_upper_bound,
            value.max_output_tokens == request.max_output_tokens,
            value.max_reasoning_tokens == request.max_reasoning_tokens,
            value.consent_id == request.consent_id,
            value.reserve_kop == request.reserve_kop,
            value.deadline_at == request.deadline_at.astimezone(UTC),
        )
    )


def _validate_provider_settings(
    settings: Settings,
    *,
    provider_id: str,
    model_id: str,
    consent_id: UUID | None,
) -> str | None:
    if not settings.paid_ai_enabled or settings.ai_provider == "disabled":
        return "paid_disabled"
    if provider_id != settings.ai_provider:
        return "provider_not_enabled"
    if provider_id not in settings.provider_allowlist or model_id not in settings.model_allowlist:
        return "provider_model_not_allowlisted"
    if provider_id == "polza":
        key = settings.polza_api_key
        if key is None or not key.get_secret_value().strip():
            return "provider_key_missing"
    else:
        return "provider_not_supported"
    if not settings.external_content_allowed:
        return "external_content_disabled"
    if consent_id is None:
        return "content_consent_missing"
    return None


def _active_admin(session: Session, subject_id: UUID) -> bool:
    return bool(
        session.scalar(
            select(Subject.id)
            .join(RoleAssignment, RoleAssignment.subject_id == Subject.id)
            .where(
                Subject.id == subject_id,
                Subject.is_active.is_(True),
                RoleAssignment.role == "admin",
            )
            .limit(1)
        )
    )


def _authorization_error(
    session: Session,
    *,
    actor_id: UUID,
    course_id: UUID,
    provider_id: str,
    purpose: str,
    consent_id: UUID | None,
    now: datetime,
) -> str | None:
    subject = session.get(Subject, actor_id)
    if subject is None or not subject.is_active:
        return "actor_inactive"
    try:
        authorize_course(session, subject, course_id, "assistant.use")
    except ResourceNotFound:
        return "course_access_denied"
    if consent_id is None:
        return "content_consent_missing"
    consent = session.scalar(
        select(ExternalProcessingConsent).where(
            ExternalProcessingConsent.id == consent_id,
            ExternalProcessingConsent.subject_id == actor_id,
            ExternalProcessingConsent.course_id == course_id,
            ExternalProcessingConsent.provider_id == provider_id,
            ExternalProcessingConsent.purpose == purpose,
            ExternalProcessingConsent.notice_version != "",
            ExternalProcessingConsent.accepted_at <= now,
            ExternalProcessingConsent.revoked_at.is_(None),
            (
                ExternalProcessingConsent.expires_at.is_(None)
                | (ExternalProcessingConsent.expires_at > now)
            ),
        )
    )
    return None if consent is not None else "content_consent_invalid"


def _snapshot_for_request(
    session: Session,
    request: CostRequest,
    settings: Settings,
    now: datetime,
) -> tuple[PriceSnapshot | None, str | None]:
    snapshot = session.get(PriceSnapshot, request.price_snapshot_id)
    if snapshot is None:
        return None, "price_snapshot_missing"
    if (
        snapshot.provider_id != request.provider_id
        or snapshot.model_id != request.model_id
        or snapshot.currency != "RUB"
        or snapshot.verified_by is None
        or not _active_admin(session, snapshot.verified_by)
        or not snapshot.tokenizer_id.strip()
    ):
        return None, "price_snapshot_unqualified"
    verified_at = snapshot.verified_at
    if verified_at.tzinfo is None:
        verified_at = verified_at.replace(tzinfo=UTC)
    captured_at = snapshot.captured_at
    if captured_at.tzinfo is None:
        captured_at = captured_at.replace(tzinfo=UTC)
    expires_at = snapshot.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    max_age = timedelta(hours=min(settings.price_max_age_hours, 24))
    if verified_at > now or captured_at > now or expires_at <= now or now - verified_at > max_age:
        return None, "price_snapshot_stale"
    return snapshot, None


def _minimum_reserve_kop(snapshot: PriceSnapshot, request: CostRequest) -> int:
    input_price = Decimal(snapshot.input_rub_per_million)
    output_price = Decimal(snapshot.output_rub_per_million)
    reasoning_price = (
        Decimal(snapshot.reasoning_rub_per_million)
        if snapshot.reasoning_rub_per_million is not None
        else None
    )
    if request.max_reasoning_tokens:
        if snapshot.reasoning_in_output:
            if request.max_reasoning_tokens > request.max_output_tokens:
                raise BudgetDenied("reasoning_bound_not_covered")
        elif reasoning_price is None:
            raise BudgetDenied("reasoning_price_unknown")

    rubles_per_million_tokens = (
        Decimal(request.input_token_upper_bound) * input_price
        + Decimal(request.max_output_tokens) * output_price
    )
    if request.max_reasoning_tokens and not snapshot.reasoning_in_output:
        assert reasoning_price is not None
        rubles_per_million_tokens += Decimal(request.max_reasoning_tokens) * reasoning_price
    exact_kop = rubles_per_million_tokens * Decimal(100) / Decimal(1_000_000)
    if exact_kop <= 0:
        raise BudgetDenied("price_snapshot_unqualified")
    return int(exact_kop.to_integral_value(rounding=ROUND_CEILING))


def _settings_limit_kop(settings: Settings, value: Decimal) -> int:
    return min(int(value * Decimal(100)), MONTHLY_HARD_CAP_KOP)


def _daily_usage(
    session: Session,
    project_id: UUID,
    day: date,
    actor_id: UUID | None = None,
) -> int:
    settled_or_held = case(
        (UsageReservation.state == "settled", UsageReservation.actual_kop),
        (UsageReservation.state.in_(ACTIVE_STATES), UsageReservation.reserve_kop),
        else_=0,
    )
    statement = select(func.coalesce(func.sum(settled_or_held), 0)).where(
        UsageReservation.project_id == project_id,
        UsageReservation.local_day == day,
    )
    if actor_id is not None:
        statement = statement.where(UsageReservation.actor_id == actor_id)
    return int(session.scalar(statement) or 0)


def _invited_reader_count(session: Session) -> int:
    count = session.scalar(
        select(func.count(func.distinct(Subject.id)))
        .join(RoleAssignment, RoleAssignment.subject_id == Subject.id)
        .where(Subject.is_active.is_(True), RoleAssignment.role == "reader")
    )
    return max(1, int(count or 0))


def _daily_budget_limit(
    session: Session,
    project_id: UUID,
    period: BudgetPeriod,
    day: date,
    monthly_limit_kop: int,
) -> BudgetDailyLimit:
    """Freeze the formula's beginning-of-day allowance for consistent same-day checks."""
    daily_limit = session.scalar(
        select(BudgetDailyLimit)
        .where(
            BudgetDailyLimit.project_id == project_id,
            BudgetDailyLimit.local_day == day,
        )
        .with_for_update()
    )
    if daily_limit is not None:
        return daily_limit
    days_left = monthrange(day.year, day.month)[1] - day.day + 1
    remaining = max(0, monthly_limit_kop - period.spent_kop - period.held_kop)
    daily_pool = min(remaining, (remaining + days_left - 1) // days_left)
    daily_limit = BudgetDailyLimit(
        project_id=project_id,
        local_day=day,
        period_start=period.period_start,
        daily_pool_kop=daily_pool,
        invited_reader_count=_invited_reader_count(session),
    )
    session.add(daily_limit)
    session.flush()
    return daily_limit


def _ensure_no_expired_dispatches(
    session: Session,
    project_id: UUID,
    now: datetime,
) -> int:
    expired = session.scalars(
        select(UsageReservation)
        .where(
            UsageReservation.project_id == project_id,
            UsageReservation.state == "dispatching",
            UsageReservation.deadline_at <= now,
        )
        .with_for_update()
    ).all()
    for reservation in expired:
        reservation.state = "unknown"
        reservation.failure_code = "crash_recovery"
    return len(expired)


def reserve(
    engine: Engine,
    request: CostRequest,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> ReservationView:
    """Atomically reserve the conservative maximum cost and one global paid slot."""
    instant = _now(now)
    if request.project_id is None:
        raise BudgetDenied("project_unavailable")
    if request.project_id != BUDGET_PROJECT_ID:
        raise BudgetDenied("project_scope_invalid")
    if request.deadline_at.astimezone(UTC) <= instant:
        raise BudgetDenied("request_deadline_expired")
    if request.environment == "eval" and request.purpose != "live_evaluation":
        raise BudgetDenied("evaluation_purpose_required")
    if request.purpose == "live_evaluation" and request.environment != "eval":
        raise BudgetDenied("evaluation_environment_required")
    if _at_month_boundary(instant):
        raise BudgetDenied("month_boundary")
    paid_limit = min(settings.paid_concurrency, MAX_PAID_SLOTS)
    call_limit = min(_settings_limit_kop(settings, settings.max_request_rub), MAX_REQUEST_KOP)
    monthly_limit = min(
        _settings_limit_kop(settings, settings.operational_stop_rub), OPERATIONAL_STOP_KOP
    )
    hard_limit = min(_settings_limit_kop(settings, settings.monthly_cap_rub), MONTHLY_HARD_CAP_KOP)
    eval_limit = min(
        _settings_limit_kop(settings, settings.live_eval_cap_rub), LIVE_EVALUATION_CAP_KOP
    )
    day = _local_day(instant)
    period_start = day.replace(day=1)

    def operation(session: Session) -> tuple[ReservationView | None, str | None]:
        existing = session.get(UsageReservation, request.reservation_id)
        if existing is not None:
            if not _request_matches(existing, request):
                return None, "idempotency_conflict"
            return _reservation_view(existing), None

        expired_count = _ensure_no_expired_dispatches(session, request.project_id, instant)
        if expired_count:
            return None, "unknown_reservation"
        state = _project_state(session, request.project_id)
        period = _period(session, request.project_id, period_start)

        settings_error = _validate_provider_settings(
            settings,
            provider_id=request.provider_id,
            model_id=request.model_id,
            consent_id=request.consent_id,
        )
        if settings_error:
            return None, settings_error
        if state.ledger_verified_at is None or state.manual_frozen:
            return None, "ledger_unverified"
        if state.emergency_frozen:
            return None, "emergency_freeze"
        if _unknown_count(session, request.project_id):
            return None, "unknown_reservation"
        authorization_error = _authorization_error(
            session,
            actor_id=request.actor_id,
            course_id=request.course_id,
            provider_id=request.provider_id,
            purpose=request.purpose,
            consent_id=request.consent_id,
            now=instant,
        )
        if authorization_error:
            return None, authorization_error

        snapshot, snapshot_error = _snapshot_for_request(session, request, settings, instant)
        if snapshot_error or snapshot is None:
            return None, snapshot_error or "price_snapshot_unqualified"
        try:
            minimum_reserve = _minimum_reserve_kop(snapshot, request)
        except BudgetDenied as exc:
            return None, exc.code
        if request.reserve_kop < minimum_reserve:
            return None, "reserve_below_price_bound"
        if request.reserve_kop > call_limit:
            return None, "per_request_cap"
        if request.reserve_kop > hard_limit:
            return None, "absolute_monthly_cap"

        if _active_slots(session, request.project_id) >= paid_limit:
            return None, "paid_concurrency"
        projected_total = period.spent_kop + period.held_kop + request.reserve_kop
        if projected_total > monthly_limit:
            return None, "operational_stop"
        if projected_total > hard_limit:
            return None, "absolute_monthly_cap"
        if (
            request.purpose == "live_evaluation"
            and period.eval_spent_kop + period.eval_held_kop + request.reserve_kop > eval_limit
        ):
            return None, "live_evaluation_cap"

        daily_limit = _daily_budget_limit(session, request.project_id, period, day, monthly_limit)
        if (
            _daily_usage(session, request.project_id, day) + request.reserve_kop
            > daily_limit.daily_pool_kop
        ):
            return None, "daily_pool"
        user_daily_cap = min(
            daily_limit.daily_pool_kop,
            (daily_limit.daily_pool_kop + daily_limit.invited_reader_count - 1)
            // daily_limit.invited_reader_count,
        )
        if (
            _daily_usage(session, request.project_id, day, request.actor_id) + request.reserve_kop
            > user_daily_cap
        ):
            return None, "user_daily_cap"

        period.held_kop += request.reserve_kop
        if request.purpose == "live_evaluation":
            period.eval_held_kop += request.reserve_kop
        reservation = UsageReservation(
            id=request.reservation_id,
            project_id=request.project_id,
            period_start=period_start,
            course_id=request.course_id,
            actor_id=request.actor_id,
            environment=request.environment,
            purpose=request.purpose,
            provider_id=request.provider_id,
            model_id=request.model_id,
            price_snapshot_id=request.price_snapshot_id,
            input_token_upper_bound=request.input_token_upper_bound,
            max_output_tokens=request.max_output_tokens,
            max_reasoning_tokens=request.max_reasoning_tokens,
            consent_id=request.consent_id,
            reserve_kop=request.reserve_kop,
            state="reserved",
            local_day=day,
            created_at=instant,
            deadline_at=request.deadline_at.astimezone(UTC),
        )
        session.add(reservation)
        state.ledger_revision += 1
        state.updated_at = instant
        session.flush()
        return _reservation_view(reservation), None

    result, denied = _run_project_transaction(engine, request.project_id, operation)
    if denied:
        raise BudgetDenied(denied)
    if result is None:
        raise BudgetDenied("reservation_unavailable")
    return result


def mark_dispatching(
    engine: Engine,
    reservation_id: UUID,
    settings: Settings,
    *,
    authorization_valid: bool,
    now: datetime | None = None,
) -> DispatchGrant:
    """Persist dispatch intent before HTTP; rights and consent must be rechecked by the caller."""
    instant = _now(now)

    def operation(session: Session) -> tuple[DispatchGrant | None, str | None]:
        reservation = session.scalar(
            select(UsageReservation).where(UsageReservation.id == reservation_id).with_for_update()
        )
        if reservation is None:
            return None, "reservation_missing"
        if reservation.state == "dispatching":
            return None, "provider_retry_forbidden"
        if reservation.state != "reserved":
            return None, "reservation_not_dispatchable"
        if not authorization_valid:
            return None, "authorization_not_revalidated"
        if reservation.deadline_at <= instant:
            return None, "request_deadline_expired"
        if _at_month_boundary(instant):
            return None, "month_boundary"
        settings_error = _validate_provider_settings(
            settings,
            provider_id=reservation.provider_id,
            model_id=reservation.model_id,
            consent_id=reservation.consent_id,
        )
        if settings_error:
            return None, settings_error
        state = _project_state(session, reservation.project_id)
        if state.ledger_verified_at is None or state.manual_frozen:
            return None, "ledger_unverified"
        if state.emergency_frozen:
            return None, "emergency_freeze"
        if _unknown_count(session, reservation.project_id):
            return None, "unknown_reservation"
        authorization_error = _authorization_error(
            session,
            actor_id=reservation.actor_id,
            course_id=reservation.course_id,
            provider_id=reservation.provider_id,
            purpose=reservation.purpose,
            consent_id=reservation.consent_id,
            now=instant,
        )
        if authorization_error:
            return None, authorization_error
        snapshot = session.get(PriceSnapshot, reservation.price_snapshot_id)
        if snapshot is None:
            return None, "price_snapshot_missing"
        verified_at = snapshot.verified_at
        expires_at = snapshot.expires_at
        if verified_at.tzinfo is None:
            verified_at = verified_at.replace(tzinfo=UTC)
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if (
            snapshot.provider_id != reservation.provider_id
            or snapshot.model_id != reservation.model_id
            or snapshot.currency != "RUB"
            or not _active_admin(session, snapshot.verified_by)
            or instant - verified_at > timedelta(hours=min(settings.price_max_age_hours, 24))
            or expires_at <= instant
        ):
            return None, "price_snapshot_stale"
        reservation.state = "dispatching"
        reservation.dispatch_started_at = instant
        state.ledger_revision += 1
        state.updated_at = instant
        return _dispatch_grant(reservation, snapshot), None

    result, denied = _run_project_transaction(
        engine, _reservation_project(engine, reservation_id), operation
    )
    if denied:
        raise BudgetDenied(denied)
    if result is None:
        raise BudgetDenied("dispatch_unavailable")
    return result


def _reservation_project(engine: Engine, reservation_id: UUID) -> UUID:
    """Read the project key needed to acquire its lock; the row is re-read under lock."""
    with Session(engine) as session:
        project_id = session.scalar(
            select(UsageReservation.project_id).where(UsageReservation.id == reservation_id)
        )
    if project_id is None:
        raise BudgetDenied("reservation_missing")
    return project_id


def release_unsent(
    engine: Engine,
    reservation_id: UUID,
    *,
    now: datetime | None = None,
) -> ReservationView:
    """Release only a reservation that was provably never marked dispatching."""
    instant = _now(now)
    project_id = _reservation_project(engine, reservation_id)

    def operation(session: Session) -> tuple[ReservationView | None, str | None]:
        reservation = session.scalar(
            select(UsageReservation).where(UsageReservation.id == reservation_id).with_for_update()
        )
        if reservation is None:
            return None, "reservation_missing"
        if reservation.state == "released":
            return _reservation_view(reservation), None
        if reservation.state != "reserved" or reservation.dispatch_started_at is not None:
            return None, "release_requires_proof_unsent"
        period = session.get(
            BudgetPeriod, (reservation.project_id, reservation.period_start), with_for_update=True
        )
        if period is None or period.held_kop < reservation.reserve_kop:
            return None, "ledger_integrity"
        period.held_kop -= reservation.reserve_kop
        if reservation.purpose == "live_evaluation":
            if period.eval_held_kop < reservation.reserve_kop:
                return None, "ledger_integrity"
            period.eval_held_kop -= reservation.reserve_kop
        reservation.state = "released"
        state = _project_state(session, reservation.project_id)
        state.ledger_revision += 1
        state.updated_at = instant
        return _reservation_view(reservation), None

    result, denied = _run_project_transaction(engine, project_id, operation)
    if denied:
        raise BudgetDenied(denied)
    if result is None:
        raise BudgetDenied("release_unavailable")
    return result


def mark_unknown(
    engine: Engine,
    reservation_id: UUID,
    *,
    reason: str,
    now: datetime | None = None,
) -> ReservationView:
    """Keep the full reserve and freeze the project after ambiguous provider dispatch."""
    if reason not in UNKNOWN_REASONS:
        raise ValueError("unknown budget failure reason")
    instant = _now(now)
    project_id = _reservation_project(engine, reservation_id)

    def operation(session: Session) -> tuple[ReservationView | None, str | None]:
        reservation = session.scalar(
            select(UsageReservation).where(UsageReservation.id == reservation_id).with_for_update()
        )
        if reservation is None:
            return None, "reservation_missing"
        if reservation.state == "unknown":
            return _reservation_view(reservation), None
        if reservation.state != "dispatching":
            return None, "unknown_requires_dispatch"
        reservation.state = "unknown"
        reservation.failure_code = reason
        state = _project_state(session, reservation.project_id)
        state.ledger_revision += 1
        state.updated_at = instant
        return _reservation_view(reservation), None

    result, denied = _run_project_transaction(engine, project_id, operation)
    if denied:
        raise BudgetDenied(denied)
    if result is None:
        raise BudgetDenied("unknown_transition_unavailable")
    return result


def recover_expired_dispatches(
    engine: Engine,
    project_id: UUID,
    *,
    now: datetime | None = None,
) -> int:
    """After a deadline, turn abandoned dispatch rows into durable unknown holds."""
    instant = _now(now)

    def operation(session: Session) -> int:
        recovered = _ensure_no_expired_dispatches(session, project_id, instant)
        if recovered:
            state = _project_state(session, project_id)
            state.ledger_revision += recovered
            state.updated_at = instant
        return recovered

    return _run_project_transaction(engine, project_id, operation)


def _actual_kop(value: Decimal) -> int:
    if not isinstance(value, Decimal):
        raise TypeError("actual_cost_rub must be Decimal")
    if not value.is_finite() or value < 0:
        raise ValueError("actual cost must be a finite nonnegative Decimal")
    return int((value * Decimal(100)).to_integral_value(rounding=ROUND_CEILING))


def parse_cost_rub_json(payload: bytes | str, *, field: str = "cost_rub") -> Decimal:
    """Decode provider JSON numeric cost without passing through binary float."""
    try:
        document = json.loads(payload, parse_float=Decimal, parse_int=Decimal)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("provider usage is not valid JSON") from exc
    if not isinstance(document, dict) or not isinstance(document.get(field), Decimal):
        raise ValueError("provider usage cost must be a JSON number")
    value = document[field]
    if not value.is_finite() or value < 0:
        raise ValueError("provider usage cost must be a finite nonnegative number")
    return value


def settle(
    engine: Engine,
    reservation_id: UUID,
    *,
    actual_cost_rub: Decimal,
    provider_id: str,
    model_id: str,
    provider_request_id: str,
    billing_period_start: date | None,
    attribution_verified: bool,
    now: datetime | None = None,
) -> ReservationView:
    """Settle once; unverified billing month leaves an unknown hold and paid freeze."""
    actual_kop = _actual_kop(actual_cost_rub)
    if not provider_request_id or len(provider_request_id) > 180:
        raise ValueError("provider request id is missing or invalid")
    instant = _now(now)
    project_id = _reservation_project(engine, reservation_id)

    def operation(session: Session) -> tuple[ReservationView | None, str | None]:
        reservation = session.scalar(
            select(UsageReservation).where(UsageReservation.id == reservation_id).with_for_update()
        )
        if reservation is None:
            return None, "reservation_missing"
        if reservation.state == "settled":
            same_result = (
                reservation.actual_kop == actual_kop
                and reservation.provider_id == provider_id
                and reservation.model_id == model_id
                and reservation.provider_request_id == provider_request_id
                and reservation.billing_period_start == billing_period_start
            )
            if same_result:
                return _reservation_view(reservation), None
            return None, "settlement_idempotency_conflict"
        if reservation.state not in {"dispatching", "unknown"}:
            return None, "settlement_requires_dispatch"
        if reservation.state == "unknown" and reservation.reported_actual_kop is not None:
            if (
                reservation.reported_actual_kop != actual_kop
                or reservation.provider_request_id not in {None, provider_request_id}
            ):
                return None, "settlement_idempotency_conflict"

        state = _project_state(session, reservation.project_id)
        if provider_id != reservation.provider_id or model_id != reservation.model_id:
            reservation.state = "unknown"
            reservation.failure_code = "provider_model_mismatch"
            reservation.reported_actual_kop = actual_kop
            reservation.provider_request_id = provider_request_id
            state.emergency_frozen = True
            state.freeze_reason = "provider_model_mismatch"
            state.ledger_revision += 1
            state.updated_at = instant
            return _reservation_view(reservation), None

        if not attribution_verified or billing_period_start is None:
            reservation.state = "unknown"
            reservation.failure_code = "billing_month_unverified"
            reservation.reported_actual_kop = actual_kop
            reservation.provider_request_id = provider_request_id
            if actual_kop > reservation.reserve_kop:
                state.emergency_frozen = True
                state.freeze_reason = "actual_over_reserve"
            state.ledger_revision += 1
            state.updated_at = instant
            return _reservation_view(reservation), None

        if billing_period_start.day != 1:
            return None, "billing_period_invalid"
        if reservation.provider_request_id not in {None, provider_request_id}:
            return None, "provider_request_id_conflict"
        if reservation.reported_actual_kop not in {None, actual_kop}:
            return None, "settlement_idempotency_conflict"

        period_starts = sorted({reservation.period_start, billing_period_start})
        for period_start in period_starts:
            _period(session, reservation.project_id, period_start)
        locked_periods = session.scalars(
            select(BudgetPeriod)
            .where(
                BudgetPeriod.project_id == reservation.project_id,
                BudgetPeriod.period_start.in_(period_starts),
            )
            .order_by(BudgetPeriod.period_start)
            .with_for_update()
        ).all()
        periods_by_start = {period.period_start: period for period in locked_periods}
        reserve_period = periods_by_start.get(reservation.period_start)
        actual_period = periods_by_start.get(billing_period_start)
        if reserve_period is None or reserve_period.held_kop < reservation.reserve_kop:
            state.emergency_frozen = True
            state.freeze_reason = "ledger_invariant_mismatch"
            state.ledger_revision += 1
            state.updated_at = instant
            return None, "ledger_integrity"
        if actual_period is None:
            state.emergency_frozen = True
            state.freeze_reason = "ledger_invariant_mismatch"
            state.ledger_revision += 1
            state.updated_at = instant
            return None, "ledger_integrity"
        reserve_period.held_kop -= reservation.reserve_kop
        actual_period.spent_kop += actual_kop
        if reservation.purpose == "live_evaluation":
            if reserve_period.eval_held_kop < reservation.reserve_kop:
                state.emergency_frozen = True
                state.freeze_reason = "ledger_invariant_mismatch"
                state.ledger_revision += 1
                state.updated_at = instant
                return None, "ledger_integrity"
            reserve_period.eval_held_kop -= reservation.reserve_kop
            actual_period.eval_spent_kop += actual_kop

        reservation.state = "settled"
        reservation.actual_kop = actual_kop
        reservation.reported_actual_kop = actual_kop
        reservation.billing_period_start = billing_period_start
        reservation.provider_request_id = provider_request_id
        reservation.settled_at = instant
        session.add(
            UsageEntry(
                reservation_id=reservation.id,
                project_id=reservation.project_id,
                billing_period_start=billing_period_start,
                actor_id=reservation.actor_id,
                purpose=reservation.purpose,
                provider_id=provider_id,
                model_id=model_id,
                provider_request_id=provider_request_id,
                amount_kop=actual_kop,
                settled_at=instant,
            )
        )
        hard_limit = MONTHLY_HARD_CAP_KOP
        operational_limit = OPERATIONAL_STOP_KOP
        actual_total = actual_period.spent_kop + actual_period.held_kop
        if actual_kop > reservation.reserve_kop:
            state.emergency_frozen = True
            state.freeze_reason = "actual_over_reserve"
        elif actual_total > operational_limit or actual_period.spent_kop > hard_limit:
            state.emergency_frozen = True
            state.freeze_reason = "settlement_exceeded_month_limit"
        state.ledger_revision += 1
        state.updated_at = instant
        session.flush()
        return _reservation_view(reservation), None

    result, denied = _run_project_transaction(engine, project_id, operation)
    if denied:
        raise BudgetDenied(denied)
    if result is None:
        raise BudgetDenied("settlement_unavailable")
    return result


def reconcile_unknown_no_charge(
    engine: Engine,
    reservation_id: UUID,
    *,
    verified_by: UUID,
    reconciliation_ref: str,
    now: datetime | None = None,
) -> ReservationView:
    """Release unknown usage only after an owner/admin-reviewed no-charge record."""
    if not reconciliation_ref.strip() or len(reconciliation_ref) > 128:
        raise ValueError("reconciliation reference is required")
    instant = _now(now)
    project_id = _reservation_project(engine, reservation_id)

    def operation(session: Session) -> tuple[ReservationView | None, str | None]:
        if not _active_admin(session, verified_by):
            return None, "ledger_admin_required"
        reservation = session.scalar(
            select(UsageReservation).where(UsageReservation.id == reservation_id).with_for_update()
        )
        if reservation is None:
            return None, "reservation_missing"
        if reservation.state == "released":
            return _reservation_view(reservation), None
        if reservation.state != "unknown":
            return None, "no_charge_reconciliation_requires_unknown"
        if reservation.reported_actual_kop not in {None, 0}:
            return None, "reported_charge_cannot_be_released"
        period = session.get(
            BudgetPeriod, (reservation.project_id, reservation.period_start), with_for_update=True
        )
        if period is None or period.held_kop < reservation.reserve_kop:
            state = _project_state(session, reservation.project_id)
            state.emergency_frozen = True
            state.freeze_reason = "ledger_invariant_mismatch"
            return None, "ledger_integrity"
        if reservation.purpose == "live_evaluation":
            if period.eval_held_kop < reservation.reserve_kop:
                state = _project_state(session, reservation.project_id)
                state.emergency_frozen = True
                state.freeze_reason = "ledger_invariant_mismatch"
                return None, "ledger_integrity"
            period.eval_held_kop -= reservation.reserve_kop
        period.held_kop -= reservation.reserve_kop
        reservation.state = "released"
        reservation.reported_actual_kop = 0
        reservation.failure_code = None
        state = _project_state(session, reservation.project_id)
        state.ledger_revision += 1
        state.updated_at = instant
        return _reservation_view(reservation), None

    result, denied = _run_project_transaction(engine, project_id, operation)
    if denied:
        raise BudgetDenied(denied)
    if result is None:
        raise BudgetDenied("no_charge_reconciliation_unavailable")
    return result


def verify_ledger(
    engine: Engine,
    project_id: UUID,
    *,
    verified_by: UUID,
    verification_ref: str,
    now: datetime | None = None,
) -> None:
    """Verify every period projection before enabling budget reservations.

    The application boundary must authorize `verified_by` as an owner/admin and
    bind the reference to reviewed billing evidence. A restore always clears this
    attestation before paid processing can resume.
    """
    if not verification_ref.strip() or len(verification_ref) > 128:
        raise ValueError("ledger verification reference is required")
    instant = _now(now)

    def operation(session: Session) -> str | None:
        if not _active_admin(session, verified_by):
            return "ledger_admin_required"
        state = _project_state(session, project_id)
        if state.emergency_frozen:
            return "emergency_freeze"
        if _unknown_count(session, project_id):
            return "unknown_reservation"

        actual_by_period: dict[date, tuple[int, int]] = {}
        for period_start, purpose, total in session.execute(
            select(
                UsageEntry.billing_period_start,
                UsageEntry.purpose,
                func.sum(UsageEntry.amount_kop),
            )
            .where(UsageEntry.project_id == project_id)
            .group_by(UsageEntry.billing_period_start, UsageEntry.purpose)
        ):
            actual, eval_actual = actual_by_period.get(period_start, (0, 0))
            amount = int(total or 0)
            actual += amount
            if purpose == "live_evaluation":
                eval_actual += amount
            actual_by_period[period_start] = (actual, eval_actual)

        held_by_period: dict[date, tuple[int, int]] = {}
        for period_start, purpose, total in session.execute(
            select(
                UsageReservation.period_start,
                UsageReservation.purpose,
                func.sum(UsageReservation.reserve_kop),
            )
            .where(
                UsageReservation.project_id == project_id,
                UsageReservation.state.in_(ACTIVE_STATES),
            )
            .group_by(UsageReservation.period_start, UsageReservation.purpose)
        ):
            held, eval_held = held_by_period.get(period_start, (0, 0))
            amount = int(total or 0)
            held += amount
            if purpose == "live_evaluation":
                eval_held += amount
            held_by_period[period_start] = (held, eval_held)

        mismatched_settlements = int(
            session.scalar(
                select(func.count())
                .select_from(UsageReservation)
                .outerjoin(UsageEntry, UsageEntry.reservation_id == UsageReservation.id)
                .where(
                    UsageReservation.project_id == project_id,
                    UsageReservation.state == "settled",
                    or_(
                        UsageEntry.id.is_(None),
                        UsageReservation.actual_kop.is_(None),
                        UsageReservation.reported_actual_kop.is_(None),
                        UsageReservation.billing_period_start.is_(None),
                        UsageReservation.provider_request_id.is_(None),
                        UsageReservation.settled_at.is_(None),
                        UsageReservation.actual_kop != UsageEntry.amount_kop,
                        UsageReservation.reported_actual_kop != UsageEntry.amount_kop,
                        UsageReservation.billing_period_start != UsageEntry.billing_period_start,
                        UsageReservation.provider_request_id != UsageEntry.provider_request_id,
                        UsageReservation.provider_id != UsageEntry.provider_id,
                        UsageReservation.model_id != UsageEntry.model_id,
                        UsageReservation.actor_id != UsageEntry.actor_id,
                        UsageReservation.purpose != UsageEntry.purpose,
                        UsageReservation.settled_at != UsageEntry.settled_at,
                        UsageReservation.project_id != UsageEntry.project_id,
                    ),
                )
            )
            or 0
        )
        usage_without_settled_reservation = int(
            session.scalar(
                select(func.count())
                .select_from(UsageEntry)
                .join(UsageReservation, UsageReservation.id == UsageEntry.reservation_id)
                .where(
                    UsageEntry.project_id == project_id,
                    or_(
                        UsageReservation.project_id != project_id,
                        UsageReservation.state != "settled",
                    ),
                )
            )
            or 0
        )

        mismatch = mismatched_settlements > 0 or usage_without_settled_reservation > 0
        periods = session.scalars(
            select(BudgetPeriod).where(BudgetPeriod.project_id == project_id).with_for_update()
        ).all()
        all_periods = (
            set(actual_by_period)
            | set(held_by_period)
            | {period.period_start for period in periods}
        )
        by_start = {period.period_start: period for period in periods}
        for period_start in all_periods:
            period = by_start.get(period_start)
            if period is None:
                mismatch = True
                break
            spent, eval_spent = actual_by_period.get(period_start, (0, 0))
            held, eval_held = held_by_period.get(period_start, (0, 0))
            if (
                period.spent_kop != spent
                or period.eval_spent_kop != eval_spent
                or period.held_kop != held
                or period.eval_held_kop != eval_held
            ):
                mismatch = True
                break
        if mismatch:
            state.ledger_verified_at = None
            state.ledger_verified_by = None
            state.emergency_frozen = True
            state.freeze_reason = "ledger_invariant_mismatch"
            state.ledger_revision += 1
            state.updated_at = instant
            return "ledger_integrity"

        state.ledger_verified_at = instant
        state.ledger_verified_by = verified_by
        state.verification_ref = verification_ref
        state.ledger_revision += 1
        state.manual_frozen = False
        state.freeze_reason = None
        state.updated_at = instant
        return None

    denied = _run_project_transaction(engine, project_id, operation)
    if denied:
        raise BudgetDenied(denied)


def mark_restored(
    engine: Engine,
    project_id: UUID,
    *,
    restore_ref: str,
    now: datetime | None = None,
) -> None:
    """Invalidate a ledger attestation after restore; the caller must verify billing again."""
    if not restore_ref.strip() or len(restore_ref) > 128:
        raise ValueError("restore reference is required")
    instant = _now(now)

    def operation(session: Session) -> None:
        state = _project_state(session, project_id)
        session.execute(delete(BudgetDailyLimit).where(BudgetDailyLimit.project_id == project_id))
        state.ledger_verified_at = None
        state.ledger_verified_by = None
        state.verification_ref = f"restore:{restore_ref}"
        state.manual_frozen = True
        state.freeze_reason = "restore_requires_ledger_review"
        state.ledger_revision += 1
        state.updated_at = instant

    _run_project_transaction(engine, project_id, operation)


def get_budget_snapshot(
    engine: Engine,
    project_id: UUID,
    *,
    now: datetime | None = None,
) -> BudgetSnapshot:
    """Return a sanitized current-month view without credentials, content, or consent data."""
    instant = _now(now)
    period_start = moscow_period_start(instant)

    def operation(session: Session) -> BudgetSnapshot:
        state = _project_state(session, project_id)
        recovered = _ensure_no_expired_dispatches(session, project_id, instant)
        if recovered:
            state.ledger_revision += recovered
            state.updated_at = instant
        period = _period(session, project_id, period_start)
        unknown_count = _unknown_count(session, project_id)
        operational_limit = OPERATIONAL_STOP_KOP
        remaining = max(0, operational_limit - period.spent_kop - period.held_kop)
        return BudgetSnapshot(
            project_id=project_id,
            period_start=period_start,
            spent_kop=period.spent_kop,
            held_kop=period.held_kop,
            eval_spent_kop=period.eval_spent_kop,
            eval_held_kop=period.eval_held_kop,
            remaining_operational_kop=remaining,
            warning=period.spent_kop + period.held_kop >= WARNING_THRESHOLD_KOP,
            paid_frozen=_is_frozen(session, state, project_id),
            active_paid_slots=_active_slots(session, project_id),
            unresolved_unknown_count=unknown_count,
        )

    return _run_project_transaction(engine, project_id, operation)
