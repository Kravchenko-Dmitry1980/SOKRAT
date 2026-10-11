"""Add course lessons, protected media assets, and transcript segments."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261009_0008_lessons"
down_revision: str | None = "20261009_0007_dialogue"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "learning_lessons",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("body_markdown", sa.Text(), server_default="", nullable=False),
        sa.Column("order_index", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_published", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("revision >= 1", name="ck_learning_lessons_revision"),
        sa.CheckConstraint("order_index >= 0", name="ck_learning_lessons_order"),
        sa.ForeignKeyConstraint(
            ["org_id", "course_id"],
            ["content_courses.org_id", "content_courses.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("org_id", "course_id", "id", name="uq_learning_lessons_scope_id"),
    )
    op.create_index(
        "ix_learning_lessons_course_published",
        "learning_lessons",
        ["org_id", "course_id", "is_published"],
    )

    op.create_table(
        "learning_media_assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("content_asset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("media_type", sa.String(length=120), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("is_published", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("duration_ms BETWEEN 1 AND 43200000", name="ck_learning_media_duration"),
        sa.CheckConstraint(
            "media_type IN ('audio/wav', 'audio/mpeg', 'video/mp4', 'video/webm')",
            name="ck_learning_media_type",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "course_id"],
            ["content_courses.org_id", "content_courses.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "content_asset_id"],
            ["content_assets.org_id", "content_assets.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("org_id", "course_id", "id", name="uq_learning_media_scope_id"),
        sa.UniqueConstraint("content_asset_id", name="uq_learning_media_content_asset"),
    )
    op.create_index(
        "ix_learning_media_course_published",
        "learning_media_assets",
        ["org_id", "course_id", "is_published"],
    )

    op.create_table(
        "learning_lesson_media",
        sa.Column("org_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("lesson_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("media_asset_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint("position >= 0", name="ck_learning_lesson_media_position"),
        sa.ForeignKeyConstraint(
            ["org_id", "course_id", "lesson_id"],
            ["learning_lessons.org_id", "learning_lessons.course_id", "learning_lessons.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "course_id", "media_asset_id"],
            [
                "learning_media_assets.org_id",
                "learning_media_assets.course_id",
                "learning_media_assets.id",
            ],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("lesson_id", "media_asset_id", name="uq_learning_lesson_media_pair"),
        sa.UniqueConstraint("lesson_id", "position", name="uq_learning_lesson_media_position"),
    )

    op.create_table(
        "learning_transcript_segments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("media_asset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("start_ms >= 0", name="ck_learning_transcript_start"),
        sa.CheckConstraint("end_ms > start_ms", name="ck_learning_transcript_end"),
        sa.ForeignKeyConstraint(
            ["org_id", "course_id", "media_asset_id"],
            [
                "learning_media_assets.org_id",
                "learning_media_assets.course_id",
                "learning_media_assets.id",
            ],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "media_asset_id", "start_ms", "end_ms", name="uq_learning_transcript_span"
        ),
    )
    op.create_index(
        "ix_learning_transcript_media_start",
        "learning_transcript_segments",
        ["media_asset_id", "start_ms"],
    )


def downgrade() -> None:
    op.drop_index("ix_learning_transcript_media_start", table_name="learning_transcript_segments")
    op.drop_table("learning_transcript_segments")
    op.drop_table("learning_lesson_media")
    op.drop_index("ix_learning_media_course_published", table_name="learning_media_assets")
    op.drop_table("learning_media_assets")
    op.drop_index("ix_learning_lessons_course_published", table_name="learning_lessons")
    op.drop_table("learning_lessons")
