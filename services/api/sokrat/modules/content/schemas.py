"""Redacted reader DTOs; storage paths and private ORM fields stay server-side."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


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


class FragmentView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    edition_id: UUID
    text: str = Field(min_length=1, max_length=12000)
    locator: dict[str, int | str]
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
