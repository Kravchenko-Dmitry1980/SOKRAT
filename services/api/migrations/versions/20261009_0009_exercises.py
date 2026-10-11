"""Add approved exercise revisions, durable attempts, and append-only feedback."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261009_0009_exercises"
down_revision: str | None = "20261009_0008_lessons"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "learning_exercises",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lesson_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("current_revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column("is_published", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("current_revision >= 1", name="ck_learning_exercises_revision"),
        sa.ForeignKeyConstraint(
            ["org_id", "course_id", "lesson_id"],
            ["learning_lessons.org_id", "learning_lessons.course_id", "learning_lessons.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("org_id", "course_id", "id", name="uq_learning_exercises_scope_id"),
    )
    op.create_index(
        "ix_learning_exercises_course_published",
        "learning_exercises",
        ["org_id", "course_id", "is_published"],
    )

    op.create_table(
        "learning_exercise_revisions",
        sa.Column("exercise_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("options", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("sample", sa.Text()),
        sa.Column("rubric", sa.JSON(), nullable=False),
        sa.Column("answer_key", sa.JSON(), nullable=False),
        sa.Column("state", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True)),
        sa.Column("approval_label", sa.String(length=200)),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("revision >= 1", name="ck_learning_exercise_revision_number"),
        sa.CheckConstraint(
            "kind IN ('self_check', 'teach_back', 'find_error')",
            name="ck_learning_exercise_revision_kind",
        ),
        sa.CheckConstraint(
            "state IN ('draft', 'published', 'archived')",
            name="ck_learning_exercise_revision_state",
        ),
        sa.CheckConstraint(
            "state <> 'published' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)",
            name="ck_learning_exercise_published_approved",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "course_id", "exercise_id"],
            ["learning_exercises.org_id", "learning_exercises.course_id", "learning_exercises.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["identity_subjects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["approved_by"], ["identity_subjects.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint(
            "org_id",
            "course_id",
            "exercise_id",
            "revision",
            name="uq_learning_exercise_revision_scope",
        ),
    )
    op.create_index(
        "ix_learning_exercise_revision_state",
        "learning_exercise_revisions",
        ["org_id", "course_id", "state"],
    )

    op.create_table(
        "learning_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("exercise_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("exercise_revision", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column(
            "shared_with_author", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("review_version", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", sa.String(length=24), server_default="submitted", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("length(answer) BETWEEN 1 AND 10000", name="ck_learning_attempt_answer"),
        sa.CheckConstraint(
            "status IN ('submitted', 'evaluated', 'awaiting_review', 'reviewed')",
            name="ck_learning_attempt_status",
        ),
        sa.CheckConstraint("exercise_revision >= 1", name="ck_learning_attempt_revision"),
        sa.CheckConstraint("review_version >= 0", name="ck_learning_attempt_review_version"),
        sa.ForeignKeyConstraint(
            ["org_id", "course_id", "exercise_id", "exercise_revision"],
            [
                "learning_exercise_revisions.org_id",
                "learning_exercise_revisions.course_id",
                "learning_exercise_revisions.exercise_id",
                "learning_exercise_revisions.revision",
            ],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["identity_subjects.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("org_id", "course_id", "id", name="uq_learning_attempts_scope_id"),
        sa.UniqueConstraint(
            "owner_id",
            "exercise_id",
            "exercise_revision",
            "idempotency_key",
            name="uq_learning_attempts_idempotency",
        ),
    )
    op.create_index(
        "ix_learning_attempts_owner_created", "learning_attempts", ["owner_id", "created_at"]
    )
    op.create_index(
        "ix_learning_attempts_shared",
        "learning_attempts",
        ["org_id", "course_id", "shared_with_author"],
    )

    op.create_table(
        "learning_attempt_feedback",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("attempt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reviewer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reviewer_type", sa.String(length=20), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("preliminary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "reviewer_type IN ('deterministic', 'ai', 'human')",
            name="ck_learning_attempt_feedback_reviewer",
        ),
        sa.CheckConstraint(
            "length(text) BETWEEN 1 AND 10000", name="ck_learning_attempt_feedback_text"
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "course_id", "attempt_id"],
            ["learning_attempts.org_id", "learning_attempts.course_id", "learning_attempts.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["reviewer_id"], ["identity_subjects.id"], ondelete="RESTRICT"),
    )
    op.create_index(
        "ix_learning_attempt_feedback_attempt",
        "learning_attempt_feedback",
        ["org_id", "course_id", "attempt_id", "created_at"],
    )

    op.add_column(
        "dialogue_messages",
        sa.Column("related_exercise_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_dialogue_messages_related_exercise",
        "dialogue_messages",
        "learning_exercises",
        ["related_exercise_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_dialogue_messages_related_exercise", "dialogue_messages", type_="foreignkey"
    )
    op.drop_column("dialogue_messages", "related_exercise_id")
    op.drop_index("ix_learning_attempt_feedback_attempt", table_name="learning_attempt_feedback")
    op.drop_table("learning_attempt_feedback")
    op.drop_index("ix_learning_attempts_shared", table_name="learning_attempts")
    op.drop_index("ix_learning_attempts_owner_created", table_name="learning_attempts")
    op.drop_table("learning_attempts")
    op.drop_index("ix_learning_exercise_revision_state", table_name="learning_exercise_revisions")
    op.drop_table("learning_exercise_revisions")
    op.drop_index("ix_learning_exercises_course_published", table_name="learning_exercises")
    op.drop_table("learning_exercises")
