"""Add project-wide budget periods, immutable prices, reservations, and usage ledger."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261009_0006_costs"
down_revision: str | None = "20261009_0005_search"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cost_budget_project_state",
        sa.Column("project_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("ledger_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ledger_verified_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("verification_ref", sa.String(length=128), nullable=True),
        sa.Column("ledger_revision", sa.Integer(), server_default="0", nullable=False),
        sa.Column("manual_frozen", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "emergency_frozen", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("freeze_reason", sa.String(length=80), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("ledger_revision >= 0", name="ck_cost_budget_state_revision"),
        sa.ForeignKeyConstraint(
            ["ledger_verified_by"], ["identity_subjects.id"], ondelete="SET NULL"
        ),
    )

    op.create_table(
        "cost_budget_periods",
        sa.Column("project_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("period_start", sa.Date(), primary_key=True),
        sa.Column("spent_kop", sa.Integer(), server_default="0", nullable=False),
        sa.Column("held_kop", sa.Integer(), server_default="0", nullable=False),
        sa.Column("eval_spent_kop", sa.Integer(), server_default="0", nullable=False),
        sa.Column("eval_held_kop", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "period_start = date_trunc('month', period_start)::date",
            name="ck_cost_budget_period_month_start",
        ),
        sa.CheckConstraint("spent_kop >= 0", name="ck_cost_budget_period_spent_nonnegative"),
        sa.CheckConstraint("held_kop >= 0", name="ck_cost_budget_period_held_nonnegative"),
        sa.CheckConstraint(
            "eval_spent_kop >= 0", name="ck_cost_budget_period_eval_spent_nonnegative"
        ),
        sa.CheckConstraint(
            "eval_held_kop >= 0", name="ck_cost_budget_period_eval_held_nonnegative"
        ),
        sa.CheckConstraint(
            "eval_spent_kop <= spent_kop", name="ck_cost_budget_eval_spent_within_total"
        ),
        sa.CheckConstraint(
            "eval_held_kop <= held_kop", name="ck_cost_budget_eval_held_within_total"
        ),
    )

    op.create_table(
        "cost_budget_daily_limits",
        sa.Column("project_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("local_day", sa.Date(), primary_key=True),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("daily_pool_kop", sa.Integer(), nullable=False),
        sa.Column("invited_reader_count", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("daily_pool_kop >= 0", name="ck_cost_budget_daily_pool_nonnegative"),
        sa.CheckConstraint(
            "invited_reader_count >= 1", name="ck_cost_budget_daily_invited_positive"
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "period_start"],
            ["cost_budget_periods.project_id", "cost_budget_periods.period_start"],
            ondelete="RESTRICT",
            name="fk_cost_budget_daily_period",
        ),
    )

    op.create_table(
        "cost_price_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider_id", sa.String(length=80), nullable=False),
        sa.Column("model_id", sa.String(length=120), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("input_rub_per_million", sa.Numeric(18, 8), nullable=False),
        sa.Column("output_rub_per_million", sa.Numeric(18, 8), nullable=False),
        sa.Column("reasoning_rub_per_million", sa.Numeric(18, 8), nullable=True),
        sa.Column("reasoning_in_output", sa.Boolean(), nullable=False),
        sa.Column("tokenizer_id", sa.String(length=120), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.CheckConstraint("currency = 'RUB'", name="ck_cost_price_currency_rub"),
        sa.CheckConstraint(
            "input_rub_per_million >= 0 AND output_rub_per_million >= 0",
            name="ck_cost_price_nonnegative",
        ),
        sa.CheckConstraint(
            "reasoning_rub_per_million IS NULL OR reasoning_rub_per_million >= 0",
            name="ck_cost_reasoning_price_nonnegative",
        ),
        sa.CheckConstraint(
            "input_rub_per_million > 0 OR output_rub_per_million > 0 OR "
            "reasoning_rub_per_million > 0",
            name="ck_cost_price_has_billable_dimension",
        ),
        sa.CheckConstraint("provider_id <> ''", name="ck_cost_price_provider_nonempty"),
        sa.CheckConstraint("model_id <> ''", name="ck_cost_price_model_nonempty"),
        sa.CheckConstraint("tokenizer_id <> ''", name="ck_cost_price_tokenizer_nonempty"),
        sa.CheckConstraint("expires_at > verified_at", name="ck_cost_price_expiry"),
        sa.ForeignKeyConstraint(["verified_by"], ["identity_subjects.id"], ondelete="RESTRICT"),
    )
    op.create_index(
        "ix_cost_price_snapshot_provider_model_verified",
        "cost_price_snapshots",
        ["provider_id", "model_id", "verified_at"],
    )

    op.create_table(
        "cost_external_processing_consents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider_id", sa.String(length=80), nullable=False),
        sa.Column("purpose", sa.String(length=24), nullable=False),
        sa.Column("notice_version", sa.String(length=80), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "purpose IN ('dialogue', 'live_evaluation')",
            name="ck_cost_external_consent_purpose",
        ),
        sa.CheckConstraint("provider_id <> ''", name="ck_cost_external_consent_provider"),
        sa.CheckConstraint("notice_version <> ''", name="ck_cost_external_consent_notice"),
        sa.CheckConstraint(
            "expires_at IS NULL OR expires_at > accepted_at",
            name="ck_cost_external_consent_expiry",
        ),
        sa.ForeignKeyConstraint(["subject_id"], ["identity_subjects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["course_id"], ["content_courses.id"], ondelete="RESTRICT"),
    )
    op.create_index(
        "ix_cost_external_consent_subject_scope",
        "cost_external_processing_consents",
        ["subject_id", "course_id", "provider_id", "purpose"],
    )

    op.create_table(
        "cost_usage_reservations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("environment", sa.String(length=16), nullable=False),
        sa.Column("purpose", sa.String(length=24), nullable=False),
        sa.Column("provider_id", sa.String(length=80), nullable=False),
        sa.Column("model_id", sa.String(length=120), nullable=False),
        sa.Column("price_snapshot_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("input_token_upper_bound", sa.Integer(), nullable=False),
        sa.Column("max_output_tokens", sa.Integer(), nullable=False),
        sa.Column("max_reasoning_tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("consent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reserve_kop", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("failure_code", sa.String(length=80), nullable=True),
        sa.Column("local_day", sa.Date(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dispatch_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actual_kop", sa.Integer(), nullable=True),
        sa.Column("reported_actual_kop", sa.Integer(), nullable=True),
        sa.Column("billing_period_start", sa.Date(), nullable=True),
        sa.Column("provider_request_id", sa.String(length=180), nullable=True),
        sa.CheckConstraint(
            "state IN ('reserved', 'dispatching', 'unknown', 'settled', 'released')",
            name="ck_cost_usage_reservation_state",
        ),
        sa.CheckConstraint(
            "environment IN ('dev', 'staging', 'pilot', 'eval')",
            name="ck_cost_usage_reservation_environment",
        ),
        sa.CheckConstraint(
            "purpose IN ('dialogue', 'live_evaluation')",
            name="ck_cost_usage_reservation_purpose",
        ),
        sa.CheckConstraint("reserve_kop BETWEEN 1 AND 200", name="ck_cost_usage_reserve_range"),
        sa.CheckConstraint(
            "input_token_upper_bound BETWEEN 1 AND 6000", name="ck_cost_usage_input_tokens"
        ),
        sa.CheckConstraint(
            "max_output_tokens BETWEEN 1 AND 700", name="ck_cost_usage_output_tokens"
        ),
        sa.CheckConstraint(
            "max_reasoning_tokens BETWEEN 0 AND 700", name="ck_cost_usage_reasoning_tokens"
        ),
        sa.CheckConstraint(
            "actual_kop IS NULL OR actual_kop >= 0", name="ck_cost_usage_actual_nonnegative"
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "period_start"],
            ["cost_budget_periods.project_id", "cost_budget_periods.period_start"],
            ondelete="RESTRICT",
            name="fk_cost_usage_reservation_period",
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["identity_subjects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["course_id"], ["content_courses.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["price_snapshot_id"], ["cost_price_snapshots.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["consent_id"], ["cost_external_processing_consents.id"], ondelete="RESTRICT"
        ),
        sa.UniqueConstraint(
            "provider_id", "provider_request_id", name="uq_cost_usage_provider_request"
        ),
    )
    op.create_index(
        "ix_cost_usage_project_state", "cost_usage_reservations", ["project_id", "state"]
    )
    op.create_index(
        "ix_cost_usage_daily_actor",
        "cost_usage_reservations",
        ["project_id", "local_day", "actor_id", "state"],
    )
    op.create_index(
        "ix_cost_usage_active_project",
        "cost_usage_reservations",
        ["project_id"],
        postgresql_where=sa.text("state IN ('reserved', 'dispatching', 'unknown')"),
    )

    op.create_table(
        "cost_usage_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("reservation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("billing_period_start", sa.Date(), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purpose", sa.String(length=24), nullable=False),
        sa.Column("provider_id", sa.String(length=80), nullable=False),
        sa.Column("model_id", sa.String(length=120), nullable=False),
        sa.Column("provider_request_id", sa.String(length=180), nullable=False),
        sa.Column("amount_kop", sa.Integer(), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_kop >= 0", name="ck_cost_usage_entry_amount_nonnegative"),
        sa.CheckConstraint(
            "purpose IN ('dialogue', 'live_evaluation')",
            name="ck_cost_usage_entry_purpose",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "billing_period_start"],
            ["cost_budget_periods.project_id", "cost_budget_periods.period_start"],
            ondelete="RESTRICT",
            name="fk_cost_usage_entry_period",
        ),
        sa.ForeignKeyConstraint(
            ["reservation_id"], ["cost_usage_reservations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["identity_subjects.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("reservation_id", name="uq_cost_usage_entry_reservation"),
        sa.UniqueConstraint(
            "provider_id", "provider_request_id", name="uq_cost_usage_entry_provider_request"
        ),
    )
    op.create_index(
        "ix_cost_usage_entry_project_period",
        "cost_usage_entries",
        ["project_id", "billing_period_start"],
    )

    op.execute(
        """
        CREATE FUNCTION reject_cost_usage_entry_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'cost usage entries are append-only';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_cost_usage_entries_append_only
        BEFORE UPDATE OR DELETE ON cost_usage_entries
        FOR EACH ROW EXECUTE FUNCTION reject_cost_usage_entry_mutation()
        """
    )
    op.execute(
        """
        CREATE FUNCTION reject_cost_price_snapshot_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'cost price snapshots are immutable';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_cost_price_snapshots_immutable
        BEFORE UPDATE OR DELETE ON cost_price_snapshots
        FOR EACH ROW EXECUTE FUNCTION reject_cost_price_snapshot_mutation()
        """
    )


def downgrade() -> None:
    op.drop_table("cost_usage_entries")
    op.drop_table("cost_usage_reservations")
    op.drop_table("cost_external_processing_consents")
    op.drop_table("cost_price_snapshots")
    op.drop_table("cost_budget_daily_limits")
    op.drop_table("cost_budget_periods")
    op.drop_table("cost_budget_project_state")
    op.execute("DROP FUNCTION reject_cost_usage_entry_mutation()")
    op.execute("DROP FUNCTION reject_cost_price_snapshot_mutation()")
