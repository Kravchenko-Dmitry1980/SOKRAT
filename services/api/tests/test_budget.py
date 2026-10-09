"""PostgreSQL contract tests for the persistent, project-wide BudgetGuard."""

from __future__ import annotations

import importlib.util
import multiprocessing
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import NamedTuple
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, func, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from sokrat.config import BUDGET_PROJECT_ID, PROJECT_ROOT, Settings
from sokrat.db import create_database_engine
from sokrat.modules.access.models import Entitlement
from sokrat.modules.content.models import Course
from sokrat.modules.identity.models import Membership, Organization, RoleAssignment, Subject

pytestmark = pytest.mark.integration
MOSCOW = ZoneInfo("Europe/Moscow")
PROVIDER_ID = "polza"
MODEL_ID = "synthetic-budget-model"
SYNTHETIC_KEY = "synthetic-only-not-a-provider-credential-0001"
_UNSET = object()


class BudgetDatabase(NamedTuple):
    schema: str
    engine: Engine
    database_url: str
    settings: Settings
    admin_id: UUID
    reader_ids: tuple[UUID, ...]
    org_id: UUID
    course_id: UUID
    price_snapshot_id: UUID
    snapshot_cache: dict[datetime, UUID]
    consent_cache: dict[tuple[UUID, str], UUID]


def _reserve_in_process(
    database_url: str,
    schema: str,
    request,
    now: datetime,
    start_gate,
    outcomes,
) -> None:
    start_gate.wait(timeout=20)
    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=1,
        max_overflow=0,
        connect_args={"connect_timeout": 5, "options": f"-c search_path={schema}"},
    )
    try:
        settings = Settings(
            _env_file=None,
            database_url=SecretStr(database_url),
            ai_provider=PROVIDER_ID,
            paid_ai_enabled=True,
            external_content_allowed=True,
            polza_api_key=SecretStr(SYNTHETIC_KEY),
            provider_allowlist=(PROVIDER_ID,),
            polza_route_allowlist=("synthetic-route",),
            model_allowlist=(MODEL_ID,),
        )
        _models, _schemas, service = _require_budget_modules()
        try:
            service.reserve(engine, request, settings, now=now)
            outcomes.put("reserved")
        except service.BudgetDenied as exc:
            outcomes.put(exc.code)
    finally:
        engine.dispose()


def _require_budget_modules():
    try:
        spec = importlib.util.find_spec("sokrat.modules.costs.service")
    except ModuleNotFoundError:
        spec = None
    if spec is None:
        pytest.fail("BudgetGuard service is not implemented yet", pytrace=False)
    from sokrat.modules.costs import models, schemas, service

    return models, schemas, service


def _new_subject(db: Session, login: str, role: str) -> Subject:
    subject = Subject(
        login=login,
        display_name=login,
        password_hash=None,
        is_active=True,
    )
    subject.assignments.append(RoleAssignment(role=role))
    db.add(subject)
    db.flush()
    return subject


def _grant_course_access(
    db: Session,
    *,
    subject_id: UUID,
    org_id: UUID,
    course_id: UUID,
) -> None:
    db.add(Membership(org_id=org_id, subject_id=subject_id, role="reader"))
    db.add(
        Entitlement(
            org_id=org_id,
            subject_id=subject_id,
            resource_type="course",
            resource_id=course_id,
            edition_id=None,
            capabilities=["assistant.use", "corpus.read"],
            offer_snapshot={"synthetic": True, "source": "budget-test"},
            version_policy="current",
        )
    )


@contextmanager
def _database(*, pool_size: int = 8) -> Iterator[BudgetDatabase]:
    models, _schemas, _service = _require_budget_modules()
    initial_settings = Settings()
    if initial_settings.database_url is None:
        pytest.skip("Project-local PostgreSQL is not configured")

    schema = f"test_budget_{uuid4().hex}"
    root_engine = create_database_engine(initial_settings)
    test_engine: Engine | None = None
    database_url = initial_settings.database_url.get_secret_value()
    try:
        with root_engine.begin() as connection:
            connection.execute(CreateSchema(schema))
        test_engine = create_engine(
            database_url,
            pool_pre_ping=True,
            pool_size=pool_size,
            max_overflow=0,
            pool_timeout=30,
            connect_args={"connect_timeout": 5, "options": f"-c search_path={schema}"},
        )
        alembic = Config(str(PROJECT_ROOT / "services" / "api" / "alembic.ini"))
        alembic.set_main_option(
            "script_location", str(PROJECT_ROOT / "services" / "api" / "migrations")
        )
        with test_engine.connect() as migration_connection:
            alembic.attributes["connection"] = migration_connection
            command.upgrade(alembic, "head")

        with Session(test_engine) as db:
            admin = _new_subject(db, f"budget-admin-{uuid4().hex}", "admin")
            reader = _new_subject(db, f"budget-reader-{uuid4().hex}", "reader")
            organization = Organization(
                slug=f"budget-test-{uuid4().hex}", name="Synthetic Budget Test"
            )
            db.add(organization)
            db.flush()
            course = Course(
                org_id=organization.id,
                title="Synthetic BudgetGuard course",
                edition_id=None,
                is_published=True,
            )
            db.add(course)
            db.flush()
            _grant_course_access(
                db,
                subject_id=reader.id,
                org_id=organization.id,
                course_id=course.id,
            )
            db.commit()
            admin_id = admin.id
            reader_id = reader.id
            org_id = organization.id
            course_id = course.id

        paid_settings = Settings(
            _env_file=None,
            database_url=SecretStr(database_url),
            ai_provider=PROVIDER_ID,
            paid_ai_enabled=True,
            external_content_allowed=True,
            polza_api_key=SecretStr(SYNTHETIC_KEY),
            provider_allowlist=(PROVIDER_ID,),
            polza_route_allowlist=("synthetic-route",),
            model_allowlist=(MODEL_ID,),
        )
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        snapshot_id = uuid4()
        with Session(test_engine) as db:
            db.add(
                models.PriceSnapshot(
                    id=snapshot_id,
                    provider_id=PROVIDER_ID,
                    model_id=MODEL_ID,
                    currency="RUB",
                    input_rub_per_million=Decimal("5000"),
                    output_rub_per_million=Decimal("5000"),
                    reasoning_rub_per_million=None,
                    reasoning_in_output=True,
                    tokenizer_id="synthetic-verified-upper-bound-v1",
                    captured_at=now,
                    verified_at=now,
                    expires_at=now + timedelta(hours=24),
                    verified_by=admin_id,
                )
            )
            db.commit()

        yield BudgetDatabase(
            schema=schema,
            engine=test_engine,
            database_url=database_url,
            settings=paid_settings,
            admin_id=admin_id,
            reader_ids=(reader_id,),
            org_id=org_id,
            course_id=course_id,
            price_snapshot_id=snapshot_id,
            snapshot_cache={now: snapshot_id},
            consent_cache={},
        )
    finally:
        if test_engine is not None:
            test_engine.dispose()
        with root_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        root_engine.dispose()


def _local_period(now: datetime) -> date:
    return now.astimezone(MOSCOW).date().replace(day=1)


def _settings_for(
    db: BudgetDatabase,
    *,
    key: bool = True,
    external_content: bool = True,
) -> Settings:
    settings = db.settings
    if not key:
        settings = settings.model_copy(update={"polza_api_key": None})
    if not external_content:
        settings = settings.model_copy(update={"external_content_allowed": False})
    return settings


def _request(
    db: BudgetDatabase,
    project_id: UUID,
    now: datetime,
    *,
    actor_id: UUID | None = None,
    input_tokens: int = 100,
    output_tokens: int = 100,
    purpose: str = "dialogue",
    environment: str = "dev",
    consent_id: UUID | None | object = _UNSET,
    price_snapshot_id: UUID | None = None,
):
    models, schemas, _service = _require_budget_modules()
    effective_actor_id = actor_id or db.reader_ids[0]
    if price_snapshot_id is None:
        effective_snapshot_id = db.snapshot_cache.get(now)
        if effective_snapshot_id is None:
            effective_snapshot_id = uuid4()
            snapshot_now = now.astimezone(UTC)
            with Session(db.engine) as session:
                session.add(
                    models.PriceSnapshot(
                        id=effective_snapshot_id,
                        provider_id=PROVIDER_ID,
                        model_id=MODEL_ID,
                        currency="RUB",
                        input_rub_per_million=Decimal("5000"),
                        output_rub_per_million=Decimal("5000"),
                        reasoning_rub_per_million=None,
                        reasoning_in_output=True,
                        tokenizer_id="synthetic-verified-upper-bound-v1",
                        captured_at=snapshot_now,
                        verified_at=snapshot_now,
                        expires_at=snapshot_now + timedelta(hours=24),
                        verified_by=db.admin_id,
                    )
                )
                session.commit()
            db.snapshot_cache[now] = effective_snapshot_id
    else:
        effective_snapshot_id = price_snapshot_id
    if consent_id is _UNSET:
        consent_key = (effective_actor_id, purpose)
        effective_consent_id = db.consent_cache.get(consent_key)
        if effective_consent_id is None:
            effective_consent_id = uuid4()
            accepted_at = now.astimezone(UTC)
            with Session(db.engine) as session:
                session.add(
                    models.ExternalProcessingConsent(
                        id=effective_consent_id,
                        subject_id=effective_actor_id,
                        course_id=db.course_id,
                        provider_id=PROVIDER_ID,
                        purpose=purpose,
                        notice_version="synthetic-consent-v1",
                        accepted_at=accepted_at,
                        expires_at=accepted_at + timedelta(days=30),
                    )
                )
                session.commit()
            db.consent_cache[consent_key] = effective_consent_id
    else:
        effective_consent_id = consent_id
    return schemas.CostRequest(
        reservation_id=uuid4(),
        project_id=project_id,
        actor_id=effective_actor_id,
        course_id=db.course_id,
        environment=environment,
        purpose=purpose,
        model_id=MODEL_ID,
        provider_id=PROVIDER_ID,
        price_snapshot_id=effective_snapshot_id,
        input_token_upper_bound=input_tokens,
        max_output_tokens=output_tokens,
        max_reasoning_tokens=0,
        reserve_kop=(input_tokens + output_tokens + 1) // 2,
        consent_id=effective_consent_id,
        deadline_at=now + timedelta(minutes=5),
    )


def _verified_ledger(db: BudgetDatabase, project_id: UUID, now: datetime) -> None:
    _models, _schemas, service = _require_budget_modules()
    service.verify_ledger(
        db.engine,
        project_id,
        verified_by=db.admin_id,
        verification_ref=f"synthetic-test-{uuid4().hex}",
        now=now,
    )


def _seed_spend(
    db: BudgetDatabase,
    project_id: UUID,
    *,
    period_start: date,
    parts: list[tuple[int, date, UUID, str]],
) -> None:
    """Seed a consistent synthetic append-only ledger for threshold tests."""
    models, _schemas, _service = _require_budget_modules()
    spent = sum(amount for amount, _day, _actor_id, _purpose in parts)
    eval_spent = sum(
        amount for amount, _day, _actor_id, purpose in parts if purpose == "live_evaluation"
    )
    with Session(db.engine) as session:
        period = models.BudgetPeriod(
            project_id=project_id,
            period_start=period_start,
            spent_kop=spent,
            held_kop=0,
            eval_spent_kop=eval_spent,
            eval_held_kop=0,
        )
        session.add(period)
        session.flush()
        reservations = []
        entries = []
        for amount, day, actor_id, purpose in parts:
            reservation_id = uuid4()
            settled_at = datetime.combine(day, datetime.min.time(), MOSCOW)
            provider_request_id = f"synthetic-history-{uuid4().hex}"
            reservations.append(
                models.UsageReservation(
                    id=reservation_id,
                    project_id=project_id,
                    period_start=period_start,
                    course_id=db.course_id,
                    actor_id=actor_id,
                    environment="dev",
                    purpose=purpose,
                    provider_id=PROVIDER_ID,
                    model_id=MODEL_ID,
                    price_snapshot_id=db.price_snapshot_id,
                    input_token_upper_bound=1,
                    max_output_tokens=1,
                    max_reasoning_tokens=0,
                    consent_id=None,
                    reserve_kop=amount,
                    state="settled",
                    local_day=day,
                    created_at=settled_at,
                    deadline_at=settled_at + timedelta(minutes=5),
                    dispatch_started_at=settled_at,
                    settled_at=settled_at,
                    actual_kop=amount,
                    reported_actual_kop=amount,
                    billing_period_start=period_start,
                    provider_request_id=provider_request_id,
                )
            )
            entries.append(
                models.UsageEntry(
                    id=uuid4(),
                    reservation_id=reservation_id,
                    project_id=project_id,
                    billing_period_start=period_start,
                    actor_id=actor_id,
                    purpose=purpose,
                    provider_id=PROVIDER_ID,
                    model_id=MODEL_ID,
                    provider_request_id=provider_request_id,
                    amount_kop=amount,
                    settled_at=settled_at,
                )
            )
        session.add_all(reservations)
        session.flush()
        session.add_all(entries)
        session.commit()


def _dispatch_and_settle(
    db: BudgetDatabase,
    reservation,
    *,
    actual_kop: int,
    now: datetime,
    billing_period_start: date | None = None,
):
    _models, _schemas, service = _require_budget_modules()
    service.mark_dispatching(
        db.engine,
        reservation.reservation_id,
        db.settings,
        authorization_valid=True,
        now=now,
    )
    return service.settle(
        db.engine,
        reservation.reservation_id,
        actual_cost_rub=Decimal(actual_kop) / Decimal(100),
        provider_id=PROVIDER_ID,
        model_id=MODEL_ID,
        provider_request_id=f"synthetic-request-{uuid4().hex}",
        billing_period_start=billing_period_start or _local_period(now),
        attribution_verified=True,
        now=now + timedelta(seconds=1),
    )


def test_monthly_stop_boundary_allows_exact_remaining_then_denies_next_kopeck() -> None:
    models, _schemas, service = _require_budget_modules()
    with _database() as db:
        project_id = BUDGET_PROJECT_ID
        now = datetime(2026, 11, 30, 20, 58, tzinfo=UTC)  # 23:58 Europe/Moscow
        period = _local_period(now)
        parts = [(200, period + timedelta(days=1), db.reader_ids[0], "dialogue")] * 449
        parts.append((100, period + timedelta(days=1), db.reader_ids[0], "dialogue"))
        _seed_spend(db, project_id, period_start=period, parts=parts)
        _verified_ledger(db, project_id, now)

        allowed = service.reserve(
            db.engine,
            _request(db, project_id, now, input_tokens=100, output_tokens=100),
            db.settings,
            now=now,
        )
        assert allowed.reserve_kop == 100
        with pytest.raises(service.BudgetDenied) as denied:
            service.reserve(
                db.engine,
                _request(db, project_id, now, input_tokens=1, output_tokens=1),
                db.settings,
                now=now,
            )
        assert denied.value.code == "operational_stop"
        current = service.get_budget_snapshot(db.engine, project_id, now=now)
        assert current.spent_kop == 89_900
        assert current.held_kop == 100
        assert current.active_paid_slots == 1


def test_budget_project_scope_cannot_be_selected_by_request() -> None:
    _models, _schemas, service = _require_budget_modules()
    with _database() as db:
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        _verified_ledger(db, BUDGET_PROJECT_ID, now)

        with pytest.raises(service.BudgetDenied) as denied:
            service.reserve(
                db.engine,
                _request(db, uuid4(), now),
                db.settings,
                now=now,
            )

        assert denied.value.code == "project_scope_invalid"


def test_fifty_parallel_reservations_never_exceed_monthly_stop_or_two_paid_slots() -> None:
    _models, _schemas, service = _require_budget_modules()
    with _database(pool_size=50) as db:
        project_id = BUDGET_PROJECT_ID
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        _verified_ledger(db, project_id, now)

        requests = [_request(db, project_id, now) for _ in range(50)]

        def attempt(index: int):
            try:
                return service.reserve(
                    db.engine,
                    requests[index],
                    db.settings,
                    now=now,
                )
            except service.BudgetDenied as exc:
                return exc

        with ThreadPoolExecutor(max_workers=50) as pool:
            outcomes = list(pool.map(attempt, range(50)))

        accepted = [outcome for outcome in outcomes if not isinstance(outcome, Exception)]
        denied = [outcome for outcome in outcomes if isinstance(outcome, service.BudgetDenied)]
        assert len(accepted) == 2
        assert len(denied) == 48
        current = service.get_budget_snapshot(db.engine, project_id, now=now)
        assert current.spent_kop + current.held_kop <= 90_000
        assert current.held_kop == 200
        assert current.active_paid_slots == 2


def test_separate_processes_share_the_global_paid_slot_ledger() -> None:
    _models, _schemas, _service = _require_budget_modules()
    with _database(pool_size=4) as db:
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        _verified_ledger(db, BUDGET_PROJECT_ID, now)
        requests = [
            _request(db, BUDGET_PROJECT_ID, now, input_tokens=1, output_tokens=1) for _ in range(3)
        ]

        context = multiprocessing.get_context("spawn")
        start_gate = context.Event()
        outcomes = context.Queue()
        processes = [
            context.Process(
                target=_reserve_in_process,
                args=(db.database_url, db.schema, request, now, start_gate, outcomes),
            )
            for request in requests
        ]
        try:
            for process in processes:
                process.start()
            start_gate.set()
            for process in processes:
                process.join(timeout=30)
            assert all(not process.is_alive() for process in processes)
            assert [process.exitcode for process in processes] == [0, 0, 0]
            results = [outcomes.get(timeout=5) for _ in processes]
        finally:
            for process in processes:
                if process.is_alive():
                    process.terminate()
                    process.join(timeout=5)
            outcomes.close()

        assert sorted(results) == ["paid_concurrency", "reserved", "reserved"]


def test_warning_threshold_includes_spend_and_reservations_at_80000_kop() -> None:
    _models, _schemas, service = _require_budget_modules()
    with _database() as db:
        project_id = BUDGET_PROJECT_ID
        now = datetime(2026, 11, 30, 20, 58, tzinfo=UTC)
        period = _local_period(now)
        parts = [(200, period + timedelta(days=1), db.reader_ids[0], "dialogue")] * 399
        parts.append((100, period + timedelta(days=1), db.reader_ids[0], "dialogue"))
        _seed_spend(db, project_id, period_start=period, parts=parts)
        _verified_ledger(db, project_id, now)

        reservation = service.reserve(
            db.engine,
            _request(db, project_id, now),
            db.settings,
            now=now,
        )
        snapshot = service.get_budget_snapshot(db.engine, project_id, now=now)
        assert reservation.reserve_kop == 100
        assert snapshot.spent_kop + snapshot.held_kop == 80_000
        assert snapshot.warning is True
        assert snapshot.paid_frozen is False


def test_settlement_is_idempotent_and_rounds_decimal_rubles_up_to_kopecks() -> None:
    models, _schemas, service = _require_budget_modules()
    with _database() as db:
        project_id = BUDGET_PROJECT_ID
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        _verified_ledger(db, project_id, now)
        reservation = service.reserve(
            db.engine,
            _request(db, project_id, now),
            db.settings,
            now=now,
        )
        service.mark_dispatching(
            db.engine, reservation.reservation_id, db.settings, authorization_valid=True, now=now
        )
        request_id = f"synthetic-request-{uuid4().hex}"
        settled = service.settle(
            db.engine,
            reservation.reservation_id,
            actual_cost_rub=Decimal("0.999"),
            provider_id=PROVIDER_ID,
            model_id=MODEL_ID,
            provider_request_id=request_id,
            billing_period_start=_local_period(now),
            attribution_verified=True,
            now=now + timedelta(seconds=1),
        )
        repeated = service.settle(
            db.engine,
            reservation.reservation_id,
            actual_cost_rub=Decimal("0.999"),
            provider_id=PROVIDER_ID,
            model_id=MODEL_ID,
            provider_request_id=request_id,
            billing_period_start=_local_period(now),
            attribution_verified=True,
            now=now + timedelta(seconds=2),
        )
        assert settled.actual_kop == 100
        assert repeated.actual_kop == 100
        assert service.parse_cost_rub_json(b'{"cost_rub": 1.001}') == Decimal("1.001")
        with pytest.raises(service.BudgetDenied) as conflicting_retry:
            service.settle(
                db.engine,
                reservation.reservation_id,
                actual_cost_rub=Decimal("1.01"),
                provider_id=PROVIDER_ID,
                model_id=MODEL_ID,
                provider_request_id=request_id,
                billing_period_start=_local_period(now),
                attribution_verified=True,
                now=now + timedelta(seconds=3),
            )
        assert conflicting_retry.value.code == "settlement_idempotency_conflict"
        with Session(db.engine) as session:
            assert session.scalar(select(func.count()).select_from(models.UsageEntry)) == 1
            with pytest.raises(DBAPIError):
                session.execute(update(models.UsageEntry).values(amount_kop=99))
            session.rollback()
        current = service.get_budget_snapshot(db.engine, project_id, now=now)
        assert current.spent_kop == 100
        assert current.held_kop == 0


def test_float_cost_is_rejected_instead_of_entering_the_decimal_ledger() -> None:
    _models, _schemas, service = _require_budget_modules()
    with _database() as db:
        project_id = BUDGET_PROJECT_ID
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        _verified_ledger(db, project_id, now)
        reservation = service.reserve(
            db.engine,
            _request(db, project_id, now),
            db.settings,
            now=now,
        )
        service.mark_dispatching(
            db.engine, reservation.reservation_id, db.settings, authorization_valid=True, now=now
        )
        with pytest.raises(TypeError, match="Decimal"):
            service.settle(
                db.engine,
                reservation.reservation_id,
                actual_cost_rub=1.00,
                provider_id=PROVIDER_ID,
                model_id=MODEL_ID,
                provider_request_id=f"synthetic-request-{uuid4().hex}",
                billing_period_start=_local_period(now),
                attribution_verified=True,
                now=now + timedelta(seconds=1),
            )
        current = service.get_budget_snapshot(db.engine, project_id, now=now)
        assert current.held_kop == reservation.reserve_kop


def test_unknown_reservation_survives_restart_and_month_change_until_verified_attribution() -> None:
    models, _schemas, service = _require_budget_modules()
    with _database() as db:
        project_id = BUDGET_PROJECT_ID
        start = datetime(2026, 11, 30, 20, 58, tzinfo=UTC)
        _verified_ledger(db, project_id, start)
        reservation = service.reserve(
            db.engine,
            _request(db, project_id, start),
            db.settings,
            now=start,
        )
        service.mark_dispatching(
            db.engine,
            reservation.reservation_id,
            db.settings,
            authorization_valid=True,
            now=start,
        )
        service.mark_unknown(
            db.engine,
            reservation.reservation_id,
            reason="timeout",
            now=start + timedelta(minutes=1),
        )

        db.engine.dispose()  # a new Engine below models a process restart
        restarted = create_engine(
            db.database_url,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 5, "options": f"-c search_path={db.schema}"},
        )
        try:
            next_month = datetime(2026, 12, 1, 0, 2, tzinfo=MOSCOW)
            snapshot = service.get_budget_snapshot(restarted, project_id, now=next_month)
            assert (
                snapshot.held_kop == 0
            )  # the snapshot is for December, the hold remains in November
            assert snapshot.paid_frozen is True
            assert snapshot.unresolved_unknown_count == 1
            with Session(restarted) as session:
                november = session.get(models.BudgetPeriod, (project_id, date(2026, 11, 1)))
                assert november is not None
                assert november.held_kop == reservation.reserve_kop
            with pytest.raises(service.BudgetDenied) as denied:
                service.reserve(
                    restarted,
                    _request(db, project_id, next_month),
                    db.settings,
                    now=next_month,
                )
            assert denied.value.code == "unknown_reservation"
            with pytest.raises(service.BudgetDenied):
                service.release_unsent(restarted, reservation.reservation_id, now=next_month)

            resolved = service.settle(
                restarted,
                reservation.reservation_id,
                actual_cost_rub=Decimal("0.75"),
                provider_id=PROVIDER_ID,
                model_id=MODEL_ID,
                provider_request_id=f"synthetic-request-{uuid4().hex}",
                billing_period_start=None,
                attribution_verified=False,
                now=next_month + timedelta(seconds=1),
            )
            assert resolved.state == "unknown"
            with pytest.raises(service.BudgetDenied):
                service.reserve(
                    restarted,
                    _request(db, project_id, next_month),
                    db.settings,
                    now=next_month + timedelta(seconds=2),
                )

            settled = service.settle(
                restarted,
                reservation.reservation_id,
                actual_cost_rub=Decimal("0.75"),
                provider_id=PROVIDER_ID,
                model_id=MODEL_ID,
                provider_request_id=resolved.provider_request_id,
                billing_period_start=date(2026, 12, 1),
                attribution_verified=True,
                now=next_month + timedelta(seconds=3),
            )
            assert settled.state == "settled"
            assert settled.actual_kop == 75
            after = service.get_budget_snapshot(restarted, project_id, now=next_month)
            assert after.paid_frozen is False
            assert after.spent_kop == 75
            assert after.held_kop == 0
            with Session(restarted) as session:
                november = session.get(models.BudgetPeriod, (project_id, date(2026, 11, 1)))
                assert november is not None
                assert november.held_kop == 0
        finally:
            restarted.dispose()


def test_expired_dispatch_after_crash_becomes_unknown_without_releasing_hold() -> None:
    _models, _schemas, service = _require_budget_modules()
    with _database() as db:
        project_id = BUDGET_PROJECT_ID
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        _verified_ledger(db, project_id, now)
        reservation = service.reserve(
            db.engine,
            _request(db, project_id, now),
            db.settings,
            now=now,
        )
        service.mark_dispatching(
            db.engine, reservation.reservation_id, db.settings, authorization_valid=True, now=now
        )

        recovered = service.recover_expired_dispatches(
            db.engine,
            project_id,
            now=reservation.deadline_at + timedelta(seconds=1),
        )
        assert recovered == 1
        snapshot = service.get_budget_snapshot(
            db.engine, project_id, now=reservation.deadline_at + timedelta(seconds=1)
        )
        assert snapshot.held_kop == reservation.reserve_kop
        assert snapshot.paid_frozen is True
        with pytest.raises(service.BudgetDenied):
            service.release_unsent(
                db.engine,
                reservation.reservation_id,
                now=reservation.deadline_at + timedelta(seconds=2),
            )


def test_snapshot_recovers_expired_dispatch_before_reporting_budget_state() -> None:
    models, _schemas, service = _require_budget_modules()
    with _database() as db:
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        _verified_ledger(db, BUDGET_PROJECT_ID, now)
        reservation = service.reserve(
            db.engine,
            _request(db, BUDGET_PROJECT_ID, now),
            db.settings,
            now=now,
        )
        service.mark_dispatching(
            db.engine,
            reservation.reservation_id,
            db.settings,
            authorization_valid=True,
            now=now,
        )

        snapshot = service.get_budget_snapshot(
            db.engine,
            BUDGET_PROJECT_ID,
            now=reservation.deadline_at + timedelta(seconds=1),
        )
        with Session(db.engine) as session:
            recovered = session.get(models.UsageReservation, reservation.reservation_id)

        assert recovered.state == "unknown"
        assert snapshot.held_kop == reservation.reserve_kop
        assert snapshot.paid_frozen is True


def test_actual_over_reserve_is_recorded_and_emergency_freezes_later_reserves() -> None:
    _models, _schemas, service = _require_budget_modules()
    with _database() as db:
        project_id = BUDGET_PROJECT_ID
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        _verified_ledger(db, project_id, now)
        reservation = service.reserve(
            db.engine,
            _request(db, project_id, now),
            db.settings,
            now=now,
        )
        service.mark_dispatching(
            db.engine, reservation.reservation_id, db.settings, authorization_valid=True, now=now
        )
        settled = service.settle(
            db.engine,
            reservation.reservation_id,
            actual_cost_rub=Decimal("1.01"),
            provider_id=PROVIDER_ID,
            model_id=MODEL_ID,
            provider_request_id=f"synthetic-request-{uuid4().hex}",
            billing_period_start=_local_period(now),
            attribution_verified=True,
            now=now + timedelta(seconds=1),
        )
        assert settled.actual_kop == 101
        snapshot = service.get_budget_snapshot(db.engine, project_id, now=now)
        assert snapshot.spent_kop == 101
        assert snapshot.held_kop == 0
        assert snapshot.paid_frozen is True
        with pytest.raises(service.BudgetDenied) as denied:
            service.reserve(
                db.engine,
                _request(db, project_id, now),
                db.settings,
                now=now + timedelta(seconds=2),
            )
        assert denied.value.code == "emergency_freeze"


def test_missing_price_key_or_content_consent_creates_no_reservation() -> None:
    models, _schemas, service = _require_budget_modules()
    with _database() as db:
        project_id = BUDGET_PROJECT_ID
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        _verified_ledger(db, project_id, now)

        with pytest.raises(service.BudgetDenied) as no_price:
            service.reserve(
                db.engine,
                _request(db, project_id, now, price_snapshot_id=uuid4()),
                db.settings,
                now=now,
            )
        assert no_price.value.code == "price_snapshot_missing"

        with pytest.raises(service.BudgetDenied) as no_key:
            service.reserve(
                db.engine,
                _request(db, project_id, now),
                _settings_for(db, key=False),
                now=now,
            )
        assert no_key.value.code == "provider_key_missing"

        with pytest.raises(service.BudgetDenied) as no_consent:
            service.reserve(
                db.engine,
                _request(db, project_id, now, consent_id=None),
                db.settings,
                now=now,
            )
        assert no_consent.value.code == "content_consent_missing"

        with pytest.raises(service.BudgetDenied) as invalid_consent:
            service.reserve(
                db.engine,
                _request(db, project_id, now, consent_id=uuid4()),
                db.settings,
                now=now,
            )
        assert invalid_consent.value.code == "content_consent_invalid"

        with Session(db.engine) as session:
            unentitled_reader = _new_subject(session, f"budget-reader-{uuid4().hex}", "reader")
            unentitled_reader_id = unentitled_reader.id
            session.commit()
        with pytest.raises(service.BudgetDenied) as no_course_access:
            service.reserve(
                db.engine,
                _request(db, project_id, now, actor_id=unentitled_reader_id),
                db.settings,
                now=now,
            )
        assert no_course_access.value.code == "course_access_denied"

        with pytest.raises(service.BudgetDenied) as external_disabled:
            service.reserve(
                db.engine,
                _request(db, project_id, now),
                _settings_for(db, external_content=False),
                now=now,
            )
        assert external_disabled.value.code == "external_content_disabled"
        with Session(db.engine) as session:
            count = session.scalar(select(func.count()).select_from(models.UsageReservation))
        assert count == 0


def test_dispatch_rechecks_revocable_consent_and_forbids_provider_retry() -> None:
    models, _schemas, service = _require_budget_modules()
    with _database() as db:
        project_id = BUDGET_PROJECT_ID
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        _verified_ledger(db, project_id, now)
        first_request = _request(db, project_id, now)
        first = service.reserve(db.engine, first_request, db.settings, now=now)
        first_dispatch = service.mark_dispatching(
            db.engine,
            first.reservation_id,
            db.settings,
            authorization_valid=True,
            now=now,
        )
        assert isinstance(first_dispatch, _schemas.DispatchGrant)
        assert first_dispatch.state == "dispatching"
        assert first_dispatch.reservation_id == first.reservation_id
        assert first_dispatch.project_id == project_id
        assert first_dispatch.actor_id == first_request.actor_id
        assert first_dispatch.course_id == first_request.course_id
        assert first_dispatch.provider_id == first_request.provider_id
        assert first_dispatch.model_id == first_request.model_id
        assert first_dispatch.price_snapshot_id == first_request.price_snapshot_id
        assert first_dispatch.input_token_upper_bound == first_request.input_token_upper_bound
        assert first_dispatch.max_output_tokens == first_request.max_output_tokens
        with Session(db.engine) as session:
            price_snapshot = session.get(models.PriceSnapshot, first_request.price_snapshot_id)
        assert price_snapshot is not None
        assert first_dispatch.input_rub_per_million == price_snapshot.input_rub_per_million
        assert first_dispatch.output_rub_per_million == price_snapshot.output_rub_per_million
        assert first_dispatch.tokenizer_id == price_snapshot.tokenizer_id
        assert first_dispatch.verified_by == price_snapshot.verified_by
        with pytest.raises(service.BudgetDenied) as retry:
            service.mark_dispatching(
                db.engine,
                first.reservation_id,
                db.settings,
                authorization_valid=True,
                now=now + timedelta(seconds=1),
            )
        assert retry.value.code == "provider_retry_forbidden"

        second_request = _request(db, project_id, now)
        second = service.reserve(db.engine, second_request, db.settings, now=now)
        with Session(db.engine) as session:
            consent = session.get(models.ExternalProcessingConsent, second_request.consent_id)
            assert consent is not None
            consent.revoked_at = now + timedelta(seconds=2)
            session.commit()
        with pytest.raises(service.BudgetDenied) as revoked:
            service.mark_dispatching(
                db.engine,
                second.reservation_id,
                db.settings,
                authorization_valid=True,
                now=now + timedelta(seconds=3),
            )
        assert revoked.value.code == "content_consent_invalid"
        released = service.release_unsent(
            db.engine, second.reservation_id, now=now + timedelta(seconds=4)
        )
        assert released.state == "released"


def test_daily_pool_and_user_cap_are_atomic_and_not_multiplied_by_invite_count() -> None:
    models, _schemas, service = _require_budget_modules()
    with _database() as db:
        project_id = BUDGET_PROJECT_ID
        now = datetime(2026, 10, 10, 9, 0, tzinfo=UTC)
        second_reader_id: UUID
        with Session(db.engine) as session:
            second_reader = _new_subject(session, f"budget-reader-{uuid4().hex}", "reader")
            _grant_course_access(
                session,
                subject_id=second_reader.id,
                org_id=db.org_id,
                course_id=db.course_id,
            )
            second_reader_id = second_reader.id
            session.commit()

        period = _local_period(now)
        prior_day = period + timedelta(days=1)
        today = now.astimezone(MOSCOW).date()
        parts = [(200, prior_day, db.reader_ids[0], "dialogue")] * 444
        parts.extend(
            [
                (190, prior_day, db.reader_ids[0], "dialogue"),
                (10, today, db.reader_ids[0], "dialogue"),
            ]
        )
        _seed_spend(db, project_id, period_start=period, parts=parts)
        _verified_ledger(db, project_id, now)

        exact_user_remainder = service.reserve(
            db.engine,
            _request(
                db,
                project_id,
                now,
                input_tokens=13,
                output_tokens=13,
            ),
            db.settings,
            now=now,
        )
        assert exact_user_remainder.reserve_kop == 13
        _dispatch_and_settle(db, exact_user_remainder, actual_kop=13, now=now)
        with pytest.raises(service.BudgetDenied) as over_user_cap:
            service.reserve(
                db.engine,
                _request(
                    db,
                    project_id,
                    now,
                    input_tokens=1,
                    output_tokens=1,
                ),
                db.settings,
                now=now,
            )
        assert over_user_cap.value.code == "user_daily_cap"

        other_user = service.reserve(
            db.engine,
            _request(
                db,
                project_id,
                now,
                actor_id=second_reader_id,
                input_tokens=1,
                output_tokens=1,
            ),
            db.settings,
            now=now,
        )
        assert other_user.reserve_kop == 1
        _dispatch_and_settle(db, other_user, actual_kop=1, now=now)
        other_user_remainder = service.reserve(
            db.engine,
            _request(
                db,
                project_id,
                now,
                actor_id=second_reader_id,
                input_tokens=22,
                output_tokens=22,
            ),
            db.settings,
            now=now,
        )
        assert other_user_remainder.reserve_kop == 22
        with pytest.raises(service.BudgetDenied) as multiplied_pool:
            service.reserve(
                db.engine,
                _request(
                    db,
                    project_id,
                    now,
                    actor_id=second_reader_id,
                    input_tokens=1,
                    output_tokens=1,
                ),
                db.settings,
                now=now,
            )
        assert multiplied_pool.value.code == "daily_pool"
        with Session(db.engine) as session:
            count = session.scalar(select(func.count()).select_from(models.UsageReservation))
        assert count == len(parts) + 3


def test_live_evaluation_subcap_is_5000_kop_across_days_and_users() -> None:
    _models, _schemas, service = _require_budget_modules()
    with _database() as db:
        project_id = BUDGET_PROJECT_ID
        second_reader_id: UUID
        with Session(db.engine) as session:
            second_reader = _new_subject(session, f"budget-reader-{uuid4().hex}", "reader")
            _grant_course_access(
                session,
                subject_id=second_reader.id,
                org_id=db.org_id,
                course_id=db.course_id,
            )
            second_reader_id = second_reader.id
            session.commit()
        _verified_ledger(db, project_id, datetime(2026, 10, 1, 9, 0, tzinfo=UTC))

        settled_total = 0
        for day, actor_ids, count in (
            (1, (db.reader_ids[0], second_reader_id), 14),
            (2, (db.reader_ids[0], second_reader_id), 11),
        ):
            for index in range(count):
                now = datetime(2026, 10, day, 9, 0, tzinfo=UTC)
                reservation = service.reserve(
                    db.engine,
                    _request(
                        db,
                        project_id,
                        now,
                        actor_id=actor_ids[index % len(actor_ids)],
                        input_tokens=200,
                        output_tokens=200,
                        purpose="live_evaluation",
                        environment="eval",
                    ),
                    db.settings,
                    now=now,
                )
                assert reservation.reserve_kop == 200
                _dispatch_and_settle(db, reservation, actual_kop=200, now=now)
                settled_total += 200

        assert settled_total == 5_000
        next_day = datetime(2026, 10, 2, 10, 0, tzinfo=UTC)
        with pytest.raises(service.BudgetDenied) as denied:
            service.reserve(
                db.engine,
                _request(
                    db,
                    project_id,
                    next_day,
                    input_tokens=1,
                    output_tokens=1,
                    purpose="live_evaluation",
                    environment="eval",
                ),
                db.settings,
                now=next_day,
            )
        assert denied.value.code == "live_evaluation_cap"
        snapshot = service.get_budget_snapshot(db.engine, project_id, now=next_day)
        assert snapshot.eval_spent_kop == 5_000


def test_eval_environment_cannot_bypass_live_evaluation_purpose_cap() -> None:
    _models, _schemas, service = _require_budget_modules()
    with _database() as db:
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        _verified_ledger(db, BUDGET_PROJECT_ID, now)

        with pytest.raises(service.BudgetDenied) as denied:
            service.reserve(
                db.engine,
                _request(db, BUDGET_PROJECT_ID, now, environment="eval", purpose="dialogue"),
                db.settings,
                now=now,
            )

        assert denied.value.code == "evaluation_purpose_required"


def test_restore_invalidates_old_ledger_attestation_and_starts_paid_off() -> None:
    _models, _schemas, service = _require_budget_modules()
    with _database() as db:
        project_id = BUDGET_PROJECT_ID
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        _verified_ledger(db, project_id, now)
        baseline = service.reserve(
            db.engine,
            _request(db, project_id, now),
            db.settings,
            now=now,
        )
        service.release_unsent(db.engine, baseline.reservation_id, now=now)
        service.mark_restored(
            db.engine,
            project_id,
            restore_ref=f"synthetic-restore-{uuid4().hex}",
            now=now + timedelta(minutes=1),
        )

        snapshot = service.get_budget_snapshot(
            db.engine, project_id, now=now + timedelta(minutes=1)
        )
        assert snapshot.paid_frozen is True
        with pytest.raises(service.BudgetDenied) as denied:
            service.reserve(
                db.engine,
                _request(db, project_id, now),
                db.settings,
                now=now + timedelta(minutes=1),
            )
        assert denied.value.code == "ledger_unverified"

        service.verify_ledger(
            db.engine,
            project_id,
            verified_by=db.admin_id,
            verification_ref=f"synthetic-post-restore-review-{uuid4().hex}",
            now=now + timedelta(minutes=2),
        )
        reverified = service.get_budget_snapshot(
            db.engine, project_id, now=now + timedelta(minutes=2)
        )
        assert reverified.paid_frozen is False


def test_verify_ledger_rejects_settled_reservation_without_usage_entry() -> None:
    models, _schemas, service = _require_budget_modules()
    with _database() as db:
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        request = _request(db, BUDGET_PROJECT_ID, now)
        _verified_ledger(db, BUDGET_PROJECT_ID, now)
        settled_at = now + timedelta(seconds=1)
        provider_request_id = f"synthetic-orphan-{uuid4().hex}"
        with Session(db.engine) as session:
            session.add(
                models.BudgetPeriod(
                    project_id=BUDGET_PROJECT_ID,
                    period_start=_local_period(now),
                    spent_kop=0,
                    held_kop=0,
                    eval_spent_kop=0,
                    eval_held_kop=0,
                )
            )
            session.add(
                models.UsageReservation(
                    id=request.reservation_id,
                    project_id=BUDGET_PROJECT_ID,
                    period_start=_local_period(now),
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
                    state="settled",
                    local_day=now.astimezone(MOSCOW).date(),
                    created_at=now,
                    deadline_at=request.deadline_at,
                    dispatch_started_at=now,
                    settled_at=settled_at,
                    actual_kop=0,
                    reported_actual_kop=0,
                    billing_period_start=_local_period(now),
                    provider_request_id=provider_request_id,
                )
            )
            session.commit()

        with pytest.raises(service.BudgetDenied) as denied:
            service.verify_ledger(
                db.engine,
                BUDGET_PROJECT_ID,
                verified_by=db.admin_id,
                verification_ref=f"synthetic-row-check-{uuid4().hex}",
                now=settled_at,
            )

        assert denied.value.code == "ledger_integrity"
        snapshot = service.get_budget_snapshot(db.engine, BUDGET_PROJECT_ID, now=settled_at)
        assert snapshot.paid_frozen is True


def test_unknown_reservation_can_be_released_only_after_verified_no_charge() -> None:
    _models, _schemas, service = _require_budget_modules()
    with _database() as db:
        project_id = BUDGET_PROJECT_ID
        now = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)
        _verified_ledger(db, project_id, now)
        reservation = service.reserve(
            db.engine,
            _request(db, project_id, now),
            db.settings,
            now=now,
        )
        service.mark_dispatching(
            db.engine, reservation.reservation_id, db.settings, authorization_valid=True, now=now
        )
        service.mark_unknown(
            db.engine,
            reservation.reservation_id,
            reason="timeout",
            now=now + timedelta(seconds=1),
        )
        released = service.reconcile_unknown_no_charge(
            db.engine,
            reservation.reservation_id,
            verified_by=db.admin_id,
            reconciliation_ref=f"synthetic-no-charge-{uuid4().hex}",
            now=now + timedelta(minutes=1),
        )
        assert released.state == "released"
        snapshot = service.get_budget_snapshot(db.engine, project_id, now=now)
        assert snapshot.held_kop == 0
        assert snapshot.paid_frozen is False
