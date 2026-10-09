"""Persistent budget, reservation, price snapshot, and append-only usage records."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..identity.models import IdentityBase


class BudgetProjectState(IdentityBase):
    """Project-wide paid switch state; new and restored ledgers require review."""

    __tablename__ = "cost_budget_project_state"
    __table_args__ = (
        CheckConstraint("ledger_revision >= 0", name="ck_cost_budget_state_revision"),
    )

    project_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    ledger_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ledger_verified_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("identity_subjects.id", ondelete="SET NULL")
    )
    verification_ref: Mapped[str | None] = mapped_column(String(128))
    ledger_revision: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    manual_frozen: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    emergency_frozen: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    freeze_reason: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class BudgetPeriod(IdentityBase):
    """Mutable monthly projection protected by the project-wide lock."""

    __tablename__ = "cost_budget_periods"
    __table_args__ = (
        CheckConstraint(
            "period_start = date_trunc('month', period_start)::date",
            name="ck_cost_budget_period_month_start",
        ),
        CheckConstraint("spent_kop >= 0", name="ck_cost_budget_period_spent_nonnegative"),
        CheckConstraint("held_kop >= 0", name="ck_cost_budget_period_held_nonnegative"),
        CheckConstraint("eval_spent_kop >= 0", name="ck_cost_budget_period_eval_spent_nonnegative"),
        CheckConstraint("eval_held_kop >= 0", name="ck_cost_budget_period_eval_held_nonnegative"),
        CheckConstraint(
            "eval_spent_kop <= spent_kop", name="ck_cost_budget_eval_spent_within_total"
        ),
        CheckConstraint("eval_held_kop <= held_kop", name="ck_cost_budget_eval_held_within_total"),
    )

    project_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    period_start: Mapped[date] = mapped_column(Date, primary_key=True)
    spent_kop: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    held_kop: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    eval_spent_kop: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    eval_held_kop: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class BudgetDailyLimit(IdentityBase):
    """Daily pool calculated once from remaining monthly funds at the day's first check."""

    __tablename__ = "cost_budget_daily_limits"
    __table_args__ = (
        CheckConstraint("daily_pool_kop >= 0", name="ck_cost_budget_daily_pool_nonnegative"),
        CheckConstraint("invited_reader_count >= 1", name="ck_cost_budget_daily_invited_positive"),
        ForeignKeyConstraint(
            ["project_id", "period_start"],
            ["cost_budget_periods.project_id", "cost_budget_periods.period_start"],
            ondelete="RESTRICT",
            name="fk_cost_budget_daily_period",
        ),
    )

    project_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    local_day: Mapped[date] = mapped_column(Date, primary_key=True)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    daily_pool_kop: Mapped[int] = mapped_column(Integer, nullable=False)
    invited_reader_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PriceSnapshot(IdentityBase):
    """Verified, immutable RUB price and token-bound qualification for one model."""

    __tablename__ = "cost_price_snapshots"
    __table_args__ = (
        CheckConstraint("currency = 'RUB'", name="ck_cost_price_currency_rub"),
        CheckConstraint(
            "input_rub_per_million >= 0 AND output_rub_per_million >= 0",
            name="ck_cost_price_nonnegative",
        ),
        CheckConstraint(
            "reasoning_rub_per_million IS NULL OR reasoning_rub_per_million >= 0",
            name="ck_cost_reasoning_price_nonnegative",
        ),
        CheckConstraint(
            "input_rub_per_million > 0 OR output_rub_per_million > 0 OR "
            "reasoning_rub_per_million > 0",
            name="ck_cost_price_has_billable_dimension",
        ),
        CheckConstraint("provider_id <> ''", name="ck_cost_price_provider_nonempty"),
        CheckConstraint("model_id <> ''", name="ck_cost_price_model_nonempty"),
        CheckConstraint("tokenizer_id <> ''", name="ck_cost_price_tokenizer_nonempty"),
        CheckConstraint("expires_at > verified_at", name="ck_cost_price_expiry"),
        Index(
            "ix_cost_price_snapshot_provider_model_verified",
            "provider_id",
            "model_id",
            "verified_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    provider_id: Mapped[str] = mapped_column(String(80), nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")
    input_rub_per_million: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    output_rub_per_million: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    reasoning_rub_per_million: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    reasoning_in_output: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tokenizer_id: Mapped[str] = mapped_column(String(120), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verified_by: Mapped[UUID] = mapped_column(
        ForeignKey("identity_subjects.id", ondelete="RESTRICT"), nullable=False
    )


class ExternalProcessingConsent(IdentityBase):
    """A participant's revocable consent for one course/provider/purpose pair."""

    __tablename__ = "cost_external_processing_consents"
    __table_args__ = (
        CheckConstraint(
            "purpose IN ('dialogue', 'live_evaluation')",
            name="ck_cost_external_consent_purpose",
        ),
        CheckConstraint("provider_id <> ''", name="ck_cost_external_consent_provider"),
        CheckConstraint("notice_version <> ''", name="ck_cost_external_consent_notice"),
        CheckConstraint(
            "expires_at IS NULL OR expires_at > accepted_at",
            name="ck_cost_external_consent_expiry",
        ),
        Index(
            "ix_cost_external_consent_subject_scope",
            "subject_id",
            "course_id",
            "provider_id",
            "purpose",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    subject_id: Mapped[UUID] = mapped_column(
        ForeignKey("identity_subjects.id", ondelete="RESTRICT"), nullable=False
    )
    course_id: Mapped[UUID] = mapped_column(
        ForeignKey("content_courses.id", ondelete="RESTRICT"), nullable=False
    )
    provider_id: Mapped[str] = mapped_column(String(80), nullable=False)
    purpose: Mapped[str] = mapped_column(String(24), nullable=False)
    notice_version: Mapped[str] = mapped_column(String(80), nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UsageReservation(IdentityBase):
    """Idempotent reservation; dispatch ambiguity keeps its reserve held."""

    __tablename__ = "cost_usage_reservations"
    __table_args__ = (
        CheckConstraint(
            "state IN ('reserved', 'dispatching', 'unknown', 'settled', 'released')",
            name="ck_cost_usage_reservation_state",
        ),
        CheckConstraint(
            "environment IN ('dev', 'staging', 'pilot', 'eval')",
            name="ck_cost_usage_reservation_environment",
        ),
        CheckConstraint(
            "purpose IN ('dialogue', 'live_evaluation')",
            name="ck_cost_usage_reservation_purpose",
        ),
        CheckConstraint("reserve_kop BETWEEN 1 AND 200", name="ck_cost_usage_reserve_range"),
        CheckConstraint(
            "input_token_upper_bound BETWEEN 1 AND 6000", name="ck_cost_usage_input_tokens"
        ),
        CheckConstraint("max_output_tokens BETWEEN 1 AND 700", name="ck_cost_usage_output_tokens"),
        CheckConstraint(
            "max_reasoning_tokens BETWEEN 0 AND 700", name="ck_cost_usage_reasoning_tokens"
        ),
        CheckConstraint(
            "actual_kop IS NULL OR actual_kop >= 0", name="ck_cost_usage_actual_nonnegative"
        ),
        ForeignKeyConstraint(
            ["project_id", "period_start"],
            ["cost_budget_periods.project_id", "cost_budget_periods.period_start"],
            ondelete="RESTRICT",
            name="fk_cost_usage_reservation_period",
        ),
        UniqueConstraint(
            "provider_id", "provider_request_id", name="uq_cost_usage_provider_request"
        ),
        Index("ix_cost_usage_project_state", "project_id", "state"),
        Index("ix_cost_usage_daily_actor", "project_id", "local_day", "actor_id", "state"),
        Index(
            "ix_cost_usage_active_project",
            "project_id",
            postgresql_where=text("state IN ('reserved', 'dispatching', 'unknown')"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    course_id: Mapped[UUID] = mapped_column(
        ForeignKey("content_courses.id", ondelete="RESTRICT"), nullable=False
    )
    actor_id: Mapped[UUID] = mapped_column(
        ForeignKey("identity_subjects.id", ondelete="RESTRICT"), nullable=False
    )
    environment: Mapped[str] = mapped_column(String(16), nullable=False)
    purpose: Mapped[str] = mapped_column(String(24), nullable=False)
    provider_id: Mapped[str] = mapped_column(String(80), nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    price_snapshot_id: Mapped[UUID] = mapped_column(
        ForeignKey("cost_price_snapshots.id", ondelete="RESTRICT"), nullable=False
    )
    input_token_upper_bound: Mapped[int] = mapped_column(Integer, nullable=False)
    max_output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    max_reasoning_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consent_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    reserve_kop: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="reserved")
    failure_code: Mapped[str | None] = mapped_column(String(80))
    local_day: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    dispatch_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actual_kop: Mapped[int | None] = mapped_column(Integer)
    reported_actual_kop: Mapped[int | None] = mapped_column(Integer)
    billing_period_start: Mapped[date | None] = mapped_column(Date)
    provider_request_id: Mapped[str | None] = mapped_column(String(180))


class UsageEntry(IdentityBase):
    """Append-only actual provider usage; corrections require a separate new record."""

    __tablename__ = "cost_usage_entries"
    __table_args__ = (
        CheckConstraint("amount_kop >= 0", name="ck_cost_usage_entry_amount_nonnegative"),
        CheckConstraint(
            "purpose IN ('dialogue', 'live_evaluation')",
            name="ck_cost_usage_entry_purpose",
        ),
        ForeignKeyConstraint(
            ["project_id", "billing_period_start"],
            ["cost_budget_periods.project_id", "cost_budget_periods.period_start"],
            ondelete="RESTRICT",
            name="fk_cost_usage_entry_period",
        ),
        UniqueConstraint("reservation_id", name="uq_cost_usage_entry_reservation"),
        UniqueConstraint(
            "provider_id", "provider_request_id", name="uq_cost_usage_entry_provider_request"
        ),
        Index("ix_cost_usage_entry_project_period", "project_id", "billing_period_start"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    reservation_id: Mapped[UUID] = mapped_column(
        ForeignKey("cost_usage_reservations.id", ondelete="RESTRICT"), nullable=False
    )
    project_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    billing_period_start: Mapped[date] = mapped_column(Date, nullable=False)
    actor_id: Mapped[UUID] = mapped_column(
        ForeignKey("identity_subjects.id", ondelete="RESTRICT"), nullable=False
    )
    purpose: Mapped[str] = mapped_column(String(24), nullable=False)
    provider_id: Mapped[str] = mapped_column(String(80), nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    provider_request_id: Mapped[str] = mapped_column(String(180), nullable=False)
    amount_kop: Mapped[int] = mapped_column(Integer, nullable=False)
    settled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
