"""Add human publication attestations, course drafts, teacher handoff, and admin idempotency."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261010_0011_publication"
down_revision: str | None = "20261009_0010_progress"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "identity_invitations",
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_identity_invitations_org_id",
        "identity_invitations",
        "identity_organizations",
        ["org_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.add_column("content_publications", sa.Column("content_snapshot", sa.JSON(), nullable=True))
    op.add_column(
        "content_publications",
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "content_publications", sa.Column("approval_label", sa.String(length=200), nullable=True)
    )
    op.add_column(
        "content_publications", sa.Column("reviewer_attestation", sa.Text(), nullable=True)
    )
    op.add_column(
        "content_publications", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "content_publications",
        sa.Column("published_by", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "content_publications",
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_content_publications_approved_by",
        "content_publications",
        "identity_subjects",
        ["approved_by"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_content_publications_published_by",
        "content_publications",
        "identity_subjects",
        ["published_by"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.add_column(
        "learning_exercises",
        sa.Column("published_revision", sa.Integer(), nullable=True),
    )
    op.execute(
        "UPDATE learning_exercises SET published_revision = current_revision WHERE is_published"
    )
    op.create_check_constraint(
        "ck_learning_exercises_published_revision",
        "learning_exercises",
        "published_revision IS NULL OR "
        "(published_revision >= 1 AND published_revision <= current_revision)",
    )

    op.create_table(
        "learning_teacher_questions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assigned_author_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("approved_context", sa.Text(), nullable=True),
        sa.Column("state", sa.String(length=16), server_default="open", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("length(question) BETWEEN 1 AND 5000", name="ck_teacher_question_text"),
        sa.CheckConstraint(
            "approved_context IS NULL OR length(approved_context) <= 2000",
            name="ck_teacher_question_context",
        ),
        sa.CheckConstraint(
            "state IN ('open', 'answered', 'closed')", name="ck_teacher_question_state"
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "course_id"],
            ["content_courses.org_id", "content_courses.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["identity_subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["assigned_author_id"], ["identity_subjects.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("org_id", "course_id", "id", name="uq_teacher_questions_scope_id"),
    )
    op.create_index(
        "ix_teacher_questions_author_created",
        "learning_teacher_questions",
        ["assigned_author_id", "created_at"],
    )
    op.create_index(
        "ix_teacher_questions_owner_created",
        "learning_teacher_questions",
        ["owner_id", "created_at"],
    )
    op.create_table(
        "learning_teacher_replies",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("question_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("length(text) BETWEEN 1 AND 10000", name="ck_teacher_reply_text"),
        sa.ForeignKeyConstraint(
            ["org_id", "course_id", "question_id"],
            [
                "learning_teacher_questions.org_id",
                "learning_teacher_questions.course_id",
                "learning_teacher_questions.id",
            ],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["author_id"], ["identity_subjects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_teacher_replies_question_created",
        "learning_teacher_replies",
        ["question_id", "created_at"],
    )

    op.create_table(
        "access_admin_requests",
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("operation", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "operation IN ('entitlement_grant', 'activation_code')",
            name="ck_access_admin_requests_operation",
        ),
        sa.CheckConstraint("request_hash ~ '^[0-9a-f]{64}$'", name="ck_access_admin_request_hash"),
        sa.ForeignKeyConstraint(["actor_id"], ["identity_subjects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("actor_id", "operation", "idempotency_key"),
    )
    op.create_index("ix_access_admin_requests_created", "access_admin_requests", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_access_admin_requests_created", table_name="access_admin_requests")
    op.drop_table("access_admin_requests")
    op.drop_constraint("fk_identity_invitations_org_id", "identity_invitations", type_="foreignkey")
    op.drop_column("identity_invitations", "org_id")
    op.drop_index("ix_teacher_replies_question_created", table_name="learning_teacher_replies")
    op.drop_table("learning_teacher_replies")
    op.drop_index("ix_teacher_questions_owner_created", table_name="learning_teacher_questions")
    op.drop_index("ix_teacher_questions_author_created", table_name="learning_teacher_questions")
    op.drop_table("learning_teacher_questions")
    op.drop_constraint(
        "ck_learning_exercises_published_revision", "learning_exercises", type_="check"
    )
    op.drop_column("learning_exercises", "published_revision")
    op.drop_constraint(
        "fk_content_publications_published_by", "content_publications", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_content_publications_approved_by", "content_publications", type_="foreignkey"
    )
    op.drop_column("content_publications", "published_at")
    op.drop_column("content_publications", "published_by")
    op.drop_column("content_publications", "approved_at")
    op.drop_column("content_publications", "reviewer_attestation")
    op.drop_column("content_publications", "approval_label")
    op.drop_column("content_publications", "approved_by")
    op.drop_column("content_publications", "content_snapshot")
