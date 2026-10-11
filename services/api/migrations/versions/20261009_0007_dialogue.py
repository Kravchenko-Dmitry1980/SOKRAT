"""Persist private conversations, one-shot dialogue jobs, and verified citations."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261009_0007_dialogue"
down_revision: str | None = "20261009_0006_costs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "dialogue_conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("edition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("mode IN ('explain', 'discuss', 'check')", name="ck_dialogue_mode"),
        sa.ForeignKeyConstraint(["owner_id"], ["identity_subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["course_id"], ["content_courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["edition_id"], ["content_editions.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("id", "owner_id", name="uq_dialogue_conversations_id_owner"),
    )
    op.create_index(
        "ix_dialogue_conversations_owner_updated",
        "dialogue_conversations",
        ["owner_id", "updated_at"],
    )

    op.create_table(
        "dialogue_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=12), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("context_selection", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("source_revision", sa.Integer(), nullable=True),
        sa.Column("synthetic", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("request_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_dialogue_message_role"),
        sa.CheckConstraint(
            "status IN ('queued', 'searching', 'answering', 'completed', "
            "'insufficient_sources', 'limited', 'unavailable', 'usage_unknown')",
            name="ck_dialogue_message_status",
        ),
        sa.CheckConstraint("length(body) BETWEEN 1 AND 30000", name="ck_dialogue_message_body"),
        sa.CheckConstraint(
            "idempotency_key IS NULL OR role = 'user'", name="ck_dialogue_message_idempotency_role"
        ),
        sa.CheckConstraint(
            "(idempotency_key IS NULL AND request_hash IS NULL) OR "
            "(idempotency_key IS NOT NULL AND request_hash ~ '^[0-9a-f]{64}$')",
            name="ck_dialogue_message_idempotency_pair",
        ),
        sa.CheckConstraint(
            "source_revision IS NULL OR source_revision >= 1",
            name="ck_dialogue_message_source_revision",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id", "owner_id"],
            ["dialogue_conversations.id", "dialogue_conversations.owner_id"],
            ondelete="CASCADE",
            name="fk_dialogue_message_conversation_owner",
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["identity_subjects.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("owner_id", "idempotency_key", name="uq_dialogue_message_idempotency"),
        sa.UniqueConstraint("id", "owner_id", name="uq_dialogue_messages_id_owner"),
    )
    op.create_index(
        "ix_dialogue_messages_conversation_created",
        "dialogue_messages",
        ["conversation_id", "created_at", "id"],
    )

    op.create_table(
        "dialogue_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_message_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("state", sa.String(length=20), server_default="queued", nullable=False),
        sa.Column("stage", sa.String(length=40), server_default="queued", nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "available_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("lease_owner", sa.String(length=120), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fencing_token", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("result_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("dispatch_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "state IN ('queued', 'running', 'succeeded', 'failed', 'usage_unknown')",
            name="ck_dialogue_jobs_state",
        ),
        sa.CheckConstraint("attempt_count BETWEEN 0 AND 1", name="ck_dialogue_jobs_attempt"),
        sa.CheckConstraint("fencing_token >= 0", name="ck_dialogue_jobs_fence"),
        sa.ForeignKeyConstraint(
            ["conversation_id", "owner_id"],
            ["dialogue_conversations.id", "dialogue_conversations.owner_id"],
            ondelete="CASCADE",
            name="fk_dialogue_job_conversation_owner",
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["identity_subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_message_id"], ["dialogue_messages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["result_id"], ["dialogue_messages.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("user_message_id", name="uq_dialogue_jobs_user_message"),
    )
    op.create_index(
        "ix_dialogue_jobs_claim", "dialogue_jobs", ["state", "available_at", "created_at"]
    )
    op.create_index("ix_dialogue_jobs_owner_created", "dialogue_jobs", ["owner_id", "created_at"])

    op.create_table(
        "dialogue_citations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("fragment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("edition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_version", sa.Integer(), nullable=False),
        sa.Column("publication_revision", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("locator", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("quote", sa.String(length=600), nullable=False),
        sa.CheckConstraint("source_version >= 1", name="ck_dialogue_citation_source_version"),
        sa.CheckConstraint(
            "publication_revision >= 1", name="ck_dialogue_citation_publication_rev"
        ),
        sa.CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_dialogue_citation_hash"),
        sa.CheckConstraint("length(quote) BETWEEN 1 AND 600", name="ck_dialogue_citation_quote"),
        sa.ForeignKeyConstraint(
            ["message_id", "owner_id"],
            ["dialogue_messages.id", "dialogue_messages.owner_id"],
            ondelete="CASCADE",
            name="fk_dialogue_citation_message_owner",
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["identity_subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["fragment_id"], ["content_fragments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["edition_id"], ["content_editions.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint(
            "message_id", "fragment_id", name="uq_dialogue_citation_message_fragment"
        ),
    )


def downgrade() -> None:
    op.drop_table("dialogue_citations")
    op.drop_index("ix_dialogue_jobs_owner_created", table_name="dialogue_jobs")
    op.drop_index("ix_dialogue_jobs_claim", table_name="dialogue_jobs")
    op.drop_table("dialogue_jobs")
    op.drop_index("ix_dialogue_messages_conversation_created", table_name="dialogue_messages")
    op.drop_table("dialogue_messages")
    op.drop_index("ix_dialogue_conversations_owner_updated", table_name="dialogue_conversations")
    op.drop_table("dialogue_conversations")
