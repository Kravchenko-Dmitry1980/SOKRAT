"""Redacted reader DTOs; storage paths and private ORM fields stay server-side."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BookLanding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(max_length=2000)
    author_display_name: str = Field(min_length=1, max_length=200)
    access_state: Literal["open", "invite_required", "unavailable"]
    edition_id: UUID | None


class ChapterView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    title: str
    first_page_index: int


class DialogueCoverage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_id: UUID
    title: str
    fragment_ids: list[UUID]


class EditionManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edition_id: UUID
    book_id: UUID
    version: int
    title: str
    page_count: int
    chapters: list[ChapterView]
    can_download: bool
    dialogue_coverage: list[DialogueCoverage]
    last_locator: dict[str, int | str] | None


class PdfLocator(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["pdf"]
    pdf_page_index: int = Field(ge=0)
    printed_page_label: str | None
    fragment_id: UUID | None


class TextLocator(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["text"]
    chapter_id: UUID | None
    paragraph_index: int = Field(ge=0)


class MediaLocator(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["media"]
    media_id: UUID
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=1)

    @model_validator(mode="after")
    def require_non_empty_interval(self) -> MediaLocator:
        if self.end_ms <= self.start_ms:
            raise ValueError("Media locator end_ms must be greater than start_ms.")
        return self


Locator = Annotated[PdfLocator | TextLocator | MediaLocator, Field(discriminator="kind")]


class FragmentView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    edition_id: UUID
    text: str = Field(min_length=1, max_length=12000)
    locator: Locator
    source_title: str = Field(min_length=1, max_length=300)


class AssetView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    display_name: str = Field(min_length=1, max_length=300)
    media_type: str = Field(min_length=1, max_length=120)
    size_bytes: int = Field(ge=1)
    state: Literal["received", "queued", "ready", "rejected"]


class ImportInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: UUID
    resource_kind: Literal["book", "lesson", "transcript", "captions"]
    resource_id: UUID
