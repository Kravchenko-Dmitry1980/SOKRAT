"""Public DTOs for authorized retrieval and private conversations."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..content.schemas import Locator
from ..learning.schemas import ExercisePublic


class SearchHit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fragment_id: UUID
    edition_id: UUID
    title: str = Field(min_length=1, max_length=300)
    snippet: str = Field(max_length=600)
    locator: Locator


class SearchHitList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hits: list[SearchHit]


class ContextSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    edition_id: UUID
    fragment_id: UUID | None = None
    locator: Locator
    selected_text: str | None = Field(default=None, max_length=2000)
    time_ms: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def media_timecode_matches_locator(self) -> ContextSelection:
        if self.locator.kind == "media":
            if (
                self.time_ms is None
                or self.time_ms < self.locator.start_ms
                or self.time_ms >= self.locator.end_ms
            ):
                raise ValueError("Media time_ms must fall inside its selected transcript interval.")
        elif self.time_ms is not None:
            raise ValueError("time_ms is supported only for media context.")
        return self


class ConversationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    course_id: UUID
    edition_id: UUID
    mode: Literal["explain", "discuss", "check"]


class ConversationView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    course_id: UUID
    edition_id: UUID
    mode: Literal["explain", "discuss", "check"]


class ConversationList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[ConversationView]
    next_cursor: str | None = None


class MessageInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    question: str = Field(min_length=1, max_length=2000)
    context: ContextSelection | None = None

    @model_validator(mode="after")
    def question_has_text(self) -> MessageInput:
        normalized = self.question.strip()
        if not normalized or any(
            ord(character) < 32 and character not in "\t\n\r" for character in normalized
        ):
            raise ValueError("Question must contain readable text without control characters.")
        return self


class MessageAccepted(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    user_message_id: UUID
    job_id: UUID
    status: Literal["queued"]


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    fragment_id: UUID
    edition_id: UUID
    source_version: int = Field(ge=1)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    locator: Locator
    quote: str = Field(min_length=1, max_length=600)
    source_url: str = Field(pattern=r"^/api/v1/fragments/")


class MessageView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    role: Literal["user", "assistant"]
    body: str
    status: Literal[
        "queued",
        "searching",
        "answering",
        "completed",
        "insufficient_sources",
        "limited",
        "unavailable",
        "usage_unknown",
    ]
    citations: list[Citation] = Field(max_length=5)
    synthetic: bool
    exercise: ExercisePublic | None = None


class MessageList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[MessageView]
    next_cursor: str | None = None
