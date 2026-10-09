"""Create persistent identity, session, invitation, and login throttle records."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261009_0002"
down_revision: str | None = "20261009_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "identity_subjects",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("login", sa.String(length=120), nullable=True),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column("password_hash", sa.String(length=512), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("login", name="uq_identity_subjects_login"),
    )
    op.create_index("ix_identity_subjects_login", "identity_subjects", ["login"], unique=True)

    op.create_table(
        "identity_roles",
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_subjects.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("role", sa.String(length=20), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("role IN ('reader', 'author', 'admin')", name="ck_identity_roles_role"),
    )

    op.create_table(
        "identity_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("expires_at > created_at", name="ck_identity_sessions_expiry"),
    )
    op.create_index("ix_identity_sessions_subject_id", "identity_sessions", ["subject_id"])

    op.create_table(
        "identity_invitations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_subjects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.CheckConstraint("role IN ('reader', 'author')", name="ck_identity_invitations_role"),
        sa.CheckConstraint("expires_at > created_at", name="ck_identity_invitations_expiry"),
    )
    op.create_index("ix_identity_invitations_subject_id", "identity_invitations", ["subject_id"])

    op.create_table(
        "identity_reset_tokens",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_subjects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.CheckConstraint("expires_at > created_at", name="ck_identity_reset_expiry"),
    )
    op.create_index("ix_identity_reset_tokens_subject_id", "identity_reset_tokens", ["subject_id"])

    op.create_table(
        "identity_login_throttles",
        sa.Column("key_hash", sa.String(length=64), primary_key=True),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("failed_count", sa.Integer(), nullable=False),
        sa.CheckConstraint("failed_count BETWEEN 0 AND 100", name="ck_identity_throttle_count"),
    )
    op.create_index(
        "ix_identity_login_throttles_window_started_at",
        "identity_login_throttles",
        ["window_started_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_identity_login_throttles_window_started_at",
        table_name="identity_login_throttles",
    )
    op.drop_table("identity_login_throttles")
    op.drop_index("ix_identity_reset_tokens_subject_id", table_name="identity_reset_tokens")
    op.drop_table("identity_reset_tokens")
    op.drop_index("ix_identity_invitations_subject_id", table_name="identity_invitations")
    op.drop_table("identity_invitations")
    op.drop_index("ix_identity_sessions_subject_id", table_name="identity_sessions")
    op.drop_table("identity_sessions")
    op.drop_table("identity_roles")
    op.drop_index("ix_identity_subjects_login", table_name="identity_subjects")
    op.drop_table("identity_subjects")
