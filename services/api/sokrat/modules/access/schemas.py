"""Public DTOs for activation and server-issued access rights."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Capability = Literal[
    "book.read",
    "book.download",
    "media.read",
    "corpus.read",
    "assistant.use",
    "lesson.read",
]


class CodeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=20, max_length=80)


class EntitlementView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    resource_id: UUID
    capabilities: list[Capability]
    expires_at: datetime | None
