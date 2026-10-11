"""Lessons, protected course media, and bounded transcript segments."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..identity.models import IdentityBase


class Lesson(IdentityBase):
    __tablename__ = "learning_lessons"
    __table_args__ = (
        UniqueConstraint("org_id", "course_id", "id", name="uq_learning_lessons_scope_id"),
        CheckConstraint("revision >= 1", name="ck_learning_lessons_revision"),
        CheckConstraint("order_index >= 0", name="ck_learning_lessons_order"),
        Index("ix_learning_lessons_course_published", "org_id", "course_id", "is_published"),
        ForeignKeyConstraint(
            ["org_id", "course_id"],
            ["content_courses.org_id", "content_courses.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    course_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body_markdown: Mapped[str] = mapped_column(Text, nullable=False, default="")
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MediaAsset(IdentityBase):
    __tablename__ = "learning_media_assets"
    __table_args__ = (
        UniqueConstraint("org_id", "course_id", "id", name="uq_learning_media_scope_id"),
        UniqueConstraint("content_asset_id", name="uq_learning_media_content_asset"),
        CheckConstraint("duration_ms BETWEEN 1 AND 43200000", name="ck_learning_media_duration"),
        CheckConstraint(
            "media_type IN ('audio/wav', 'audio/mpeg', 'video/mp4', 'video/webm')",
            name="ck_learning_media_type",
        ),
        ForeignKeyConstraint(
            ["org_id", "course_id"],
            ["content_courses.org_id", "content_courses.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "content_asset_id"],
            ["content_assets.org_id", "content_assets.id"],
            ondelete="RESTRICT",
        ),
        Index("ix_learning_media_course_published", "org_id", "course_id", "is_published"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    course_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    content_asset_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    media_type: Mapped[str] = mapped_column(String(120), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LessonMedia(IdentityBase):
    __tablename__ = "learning_lesson_media"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "course_id", "lesson_id"],
            ["learning_lessons.org_id", "learning_lessons.course_id", "learning_lessons.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "course_id", "media_asset_id"],
            [
                "learning_media_assets.org_id",
                "learning_media_assets.course_id",
                "learning_media_assets.id",
            ],
            ondelete="CASCADE",
        ),
        UniqueConstraint("lesson_id", "media_asset_id", name="uq_learning_lesson_media_pair"),
        UniqueConstraint("lesson_id", "position", name="uq_learning_lesson_media_position"),
        CheckConstraint("position >= 0", name="ck_learning_lesson_media_position"),
    )

    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    course_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    lesson_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    media_asset_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class TranscriptSegment(IdentityBase):
    __tablename__ = "learning_transcript_segments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "course_id", "media_asset_id"],
            [
                "learning_media_assets.org_id",
                "learning_media_assets.course_id",
                "learning_media_assets.id",
            ],
            ondelete="CASCADE",
        ),
        CheckConstraint("start_ms >= 0", name="ck_learning_transcript_start"),
        CheckConstraint("end_ms > start_ms", name="ck_learning_transcript_end"),
        UniqueConstraint(
            "media_asset_id", "start_ms", "end_ms", name="uq_learning_transcript_span"
        ),
        Index("ix_learning_transcript_media_start", "media_asset_id", "start_ms"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    course_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    media_asset_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    start_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    end_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Exercise(IdentityBase):
    __tablename__ = "learning_exercises"
    __table_args__ = (
        UniqueConstraint("org_id", "course_id", "id", name="uq_learning_exercises_scope_id"),
        ForeignKeyConstraint(
            ["org_id", "course_id", "lesson_id"],
            ["learning_lessons.org_id", "learning_lessons.course_id", "learning_lessons.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("current_revision >= 1", name="ck_learning_exercises_revision"),
        Index("ix_learning_exercises_course_published", "org_id", "course_id", "is_published"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    course_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    lesson_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    current_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    published_revision: Mapped[int | None] = mapped_column(Integer)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ExerciseRevision(IdentityBase):
    __tablename__ = "learning_exercise_revisions"
    __table_args__ = (
        UniqueConstraint(
            "org_id",
            "course_id",
            "exercise_id",
            "revision",
            name="uq_learning_exercise_revision_scope",
        ),
        ForeignKeyConstraint(
            ["org_id", "course_id", "exercise_id"],
            ["learning_exercises.org_id", "learning_exercises.course_id", "learning_exercises.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(["created_by"], ["identity_subjects.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["approved_by"], ["identity_subjects.id"], ondelete="RESTRICT"),
        CheckConstraint("revision >= 1", name="ck_learning_exercise_revision_number"),
        CheckConstraint(
            "kind IN ('self_check', 'teach_back', 'find_error')",
            name="ck_learning_exercise_revision_kind",
        ),
        CheckConstraint(
            "state IN ('draft', 'published', 'archived')",
            name="ck_learning_exercise_revision_state",
        ),
        CheckConstraint(
            "state <> 'published' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)",
            name="ck_learning_exercise_published_approved",
        ),
        Index("ix_learning_exercise_revision_state", "org_id", "course_id", "state"),
    )

    exercise_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    course_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[list[dict[str, str]]] = mapped_column(JSON, nullable=False, default=list)
    sample: Mapped[str | None] = mapped_column(Text)
    rubric: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    answer_key: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    approved_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    approval_label: Mapped[str | None] = mapped_column(String(200))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Attempt(IdentityBase):
    __tablename__ = "learning_attempts"
    __table_args__ = (
        UniqueConstraint("org_id", "course_id", "id", name="uq_learning_attempts_scope_id"),
        UniqueConstraint(
            "owner_id",
            "exercise_id",
            "exercise_revision",
            "idempotency_key",
            name="uq_learning_attempts_idempotency",
        ),
        ForeignKeyConstraint(
            ["org_id", "course_id", "exercise_id", "exercise_revision"],
            [
                "learning_exercise_revisions.org_id",
                "learning_exercise_revisions.course_id",
                "learning_exercise_revisions.exercise_id",
                "learning_exercise_revisions.revision",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["owner_id"], ["identity_subjects.id"], ondelete="CASCADE"),
        CheckConstraint("length(answer) BETWEEN 1 AND 10000", name="ck_learning_attempt_answer"),
        CheckConstraint(
            "status IN ('submitted', 'evaluated', 'awaiting_review', 'reviewed')",
            name="ck_learning_attempt_status",
        ),
        CheckConstraint("exercise_revision >= 1", name="ck_learning_attempt_revision"),
        CheckConstraint("review_version >= 0", name="ck_learning_attempt_review_version"),
        Index("ix_learning_attempts_owner_created", "owner_id", "created_at"),
        Index("ix_learning_attempts_shared", "org_id", "course_id", "shared_with_author"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    course_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    owner_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    exercise_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    exercise_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    idempotency_key: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    shared_with_author: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    review_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="submitted")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AttemptFeedback(IdentityBase):
    __tablename__ = "learning_attempt_feedback"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "course_id", "attempt_id"],
            ["learning_attempts.org_id", "learning_attempts.course_id", "learning_attempts.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(["reviewer_id"], ["identity_subjects.id"], ondelete="RESTRICT"),
        CheckConstraint(
            "reviewer_type IN ('deterministic', 'ai', 'human')",
            name="ck_learning_attempt_feedback_reviewer",
        ),
        CheckConstraint(
            "length(text) BETWEEN 1 AND 10000", name="ck_learning_attempt_feedback_text"
        ),
        Index(
            "ix_learning_attempt_feedback_attempt",
            "org_id",
            "course_id",
            "attempt_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    course_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    attempt_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    reviewer_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    reviewer_type: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    preliminary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LearningProgress(IdentityBase):
    """The latest server-acknowledged locator for one owner and course."""

    __tablename__ = "learning_progress"
    __table_args__ = (
        ForeignKeyConstraint(["owner_id"], ["identity_subjects.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(
            ["org_id", "course_id"],
            ["content_courses.org_id", "content_courses.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("version >= 1", name="ck_learning_progress_version"),
        Index("ix_learning_progress_owner_updated", "owner_id", "updated_at"),
    )

    owner_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    course_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    locator: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class LearningNote(IdentityBase):
    """An owner-private note pinned to one immutable book edition."""

    __tablename__ = "learning_notes"
    __table_args__ = (
        ForeignKeyConstraint(["owner_id"], ["identity_subjects.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(
            ["org_id", "edition_id"],
            ["content_editions.org_id", "content_editions.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("length(body) BETWEEN 1 AND 10000", name="ck_learning_notes_body"),
        CheckConstraint("version >= 1", name="ck_learning_notes_version"),
        Index("ix_learning_notes_owner_updated", "owner_id", "updated_at"),
        Index("ix_learning_notes_edition_owner", "org_id", "edition_id", "owner_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    edition_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    locator: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
