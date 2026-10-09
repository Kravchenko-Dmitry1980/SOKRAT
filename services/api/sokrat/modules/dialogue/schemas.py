"""Public retrieval response schemas."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..content.schemas import Locator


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
