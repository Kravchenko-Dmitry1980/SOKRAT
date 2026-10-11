"""Public job status without private payload or storage metadata."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class JobView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    state: Literal["queued", "running", "succeeded", "failed", "usage_unknown"]
    stage: str
    result_id: UUID | None
    error_code: str | None
