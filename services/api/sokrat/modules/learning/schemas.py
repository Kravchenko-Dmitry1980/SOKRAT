"""Public course-lesson and media transcript DTOs."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..content.schemas import Locator


class LessonView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    course_id: UUID
    edition_id: UUID
    revision: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=300)
    text: str = Field(max_length=50_000)
    media_refs: list[UUID]
    media_assets: list[MediaAssetView]
    transcript_refs: list[UUID]
    exercise_ids: list[UUID]
    synthetic: bool


class MediaAssetView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    media_type: Literal["audio/wav", "audio/mpeg", "video/mp4", "video/webm"]
    duration_ms: int = Field(ge=1, le=43_200_000)
    synthetic: bool


class LessonList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[LessonView]


class TranscriptSegmentView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=4000)


class TranscriptView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    media_id: UUID
    segments: list[TranscriptSegmentView]


ExerciseKind = Literal["self_check", "teach_back", "find_error"]


class ExerciseOption(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=2000)


class ExercisePublic(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    revision: int = Field(ge=1)
    kind: ExerciseKind
    prompt: str = Field(min_length=1, max_length=5000)
    options: list[ExerciseOption] = Field(max_length=10)
    sample: str | None = Field(default=None, max_length=5000)
    synthetic: bool


RubricText = Annotated[str, Field(min_length=1, max_length=2000)]


class ExerciseRubric(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    expected_option_id: str | None = Field(default=None, max_length=80)
    acceptable_answer: str | None = Field(default=None, max_length=2000)
    required_concepts: list[RubricText] = Field(max_length=40)
    common_errors: list[RubricText] = Field(max_length=40)

    @model_validator(mode="after")
    def rubric_text_has_aggregate_limit(self) -> ExerciseRubric:
        if sum(map(len, self.required_concepts)) + sum(map(len, self.common_errors)) > 20_000:
            raise ValueError("Combined rubric text must not exceed 20000 characters.")
        return self


class ExerciseDraftInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    lesson_id: UUID
    kind: ExerciseKind
    prompt: str = Field(min_length=1, max_length=5000)
    options: list[ExerciseOption] = Field(default_factory=list, max_length=10)
    sample: str | None = Field(default=None, max_length=5000)
    rubric: ExerciseRubric
    expected_version: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_kind_fields(self) -> ExerciseDraftInput:
        if self.kind == "self_check":
            if len(self.options) < 2 or not self.rubric.expected_option_id:
                raise ValueError(
                    "A self-check needs at least two options and a private expected option."
                )
            if self.rubric.expected_option_id not in {option.id for option in self.options}:
                raise ValueError("The private expected option must match one supplied option.")
        elif self.kind == "find_error" and not (self.sample and self.sample.strip()):
            raise ValueError("A find-error exercise needs an explicit sample.")
        return self


class ExerciseDraftView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    publication_id: UUID | None = None
    lesson_id: UUID
    revision: int = Field(ge=1)
    state: Literal["draft", "published", "archived"]
    approved_by: UUID | None
    approval_label: str | None
    approved_at: datetime | None
    published_at: datetime | None


class AttemptInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    exercise_revision: int = Field(ge=1)
    answer: str = Field(min_length=1, max_length=10000)
    share_with_author: bool = False

    @model_validator(mode="after")
    def answer_has_readable_text(self) -> AttemptInput:
        if not self.answer.strip():
            raise ValueError("Answer must contain readable text.")
        return self


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    assessment: str = Field(min_length=1, max_length=10000)
    expected_version: int = Field(ge=0)

    @model_validator(mode="after")
    def assessment_has_readable_text(self) -> ReviewInput:
        if not self.assessment.strip():
            raise ValueError("Assessment must contain readable text.")
        return self


class FeedbackView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str
    preliminary: bool
    reviewer_type: Literal["deterministic", "ai", "human"]


class AttemptView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    exercise_id: UUID
    exercise_revision: int = Field(ge=1)
    review_version: int = Field(ge=0)
    status: Literal["submitted", "evaluated", "awaiting_review", "reviewed"]
    submitted_answer: str
    shared_with_author: bool
    feedback: FeedbackView | None


class AttemptList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[AttemptView]


class ProgressInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    locator: Locator
    expected_version: int = Field(ge=0)


class ProgressView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    resource_id: UUID
    locator: Locator
    version: int = Field(ge=1)
    saved_at: datetime


class LearningCourseView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    course_id: UUID
    edition_id: UUID
    resume_lesson_id: UUID | None
    title: str = Field(min_length=1, max_length=300)
    last_locator: Locator | None
    progress_version: int | None = Field(ge=1)
    pending_attempts: int = Field(ge=0)


class LearningView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    courses: list[LearningCourseView]


class NoteInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    body: str = Field(min_length=1, max_length=10_000)
    locator: Locator
    edition_id: UUID
    expected_version: int = Field(ge=0)

    @model_validator(mode="after")
    def body_has_readable_text(self) -> NoteInput:
        if not self.body.strip():
            raise ValueError("Note body must contain readable text.")
        return self


class NoteView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    body: str
    locator: Locator
    edition_id: UUID
    version: int = Field(ge=1)


class NoteList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[NoteView]
    next_cursor: str | None = None
