"""Add owner-scoped learning progress and revision-scoped private notes."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261009_0010_progress"
down_revision: str | None = "20261009_0009_exercises"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "learning_progress",
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("locator", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("version >= 1", name="ck_learning_progress_version"),
        sa.ForeignKeyConstraint(["owner_id"], ["identity_subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["org_id", "course_id"],
            ["content_courses.org_id", "content_courses.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("owner_id", "course_id", name="pk_learning_progress"),
    )
    op.create_index(
        "ix_learning_progress_owner_updated", "learning_progress", ["owner_id", "updated_at"]
    )

    op.create_table(
        "learning_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("edition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("locator", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("length(body) BETWEEN 1 AND 10000", name="ck_learning_notes_body"),
        sa.CheckConstraint("version >= 1", name="ck_learning_notes_version"),
        sa.ForeignKeyConstraint(["owner_id"], ["identity_subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["org_id", "edition_id"],
            ["content_editions.org_id", "content_editions.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_learning_notes"),
    )
    op.create_index("ix_learning_notes_owner_updated", "learning_notes", ["owner_id", "updated_at"])
    op.create_index(
        "ix_learning_notes_edition_owner",
        "learning_notes",
        ["org_id", "edition_id", "owner_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_learning_notes_edition_owner", table_name="learning_notes")
    op.drop_index("ix_learning_notes_owner_updated", table_name="learning_notes")
    op.drop_table("learning_notes")
    op.drop_index("ix_learning_progress_owner_updated", table_name="learning_progress")
    op.drop_table("learning_progress")
