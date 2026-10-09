"""Validated internal DTOs for budget reservations and safe snapshots."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CostRequest(BaseModel):
    """Server-built request; callers cannot supply provider credentials or raw content."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    reservation_id: UUID
    project_id: UUID
    actor_id: UUID
    course_id: UUID
    environment: Literal["dev", "staging", "pilot", "eval"]
    purpose: Literal["dialogue", "live_evaluation"]
    model_id: str = Field(min_length=1, max_length=120)
    provider_id: str = Field(min_length=1, max_length=80)
    price_snapshot_id: UUID
    input_token_upper_bound: int = Field(ge=1, le=6000)
    max_output_tokens: int = Field(ge=1, le=700)
    max_reasoning_tokens: int = Field(default=0, ge=0, le=700)
    reserve_kop: int = Field(ge=1, le=200)
    consent_id: UUID | None
    deadline_at: datetime

    @field_validator("deadline_at")
    @classmethod
    def deadline_must_be_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("deadline must include a timezone")
        return value


class ReservationView(BaseModel):
    model_config = ConfigDict(frozen=True)

    reservation_id: UUID
    project_id: UUID
    state: Literal["reserved", "dispatching", "unknown", "settled", "released"]
    reserve_kop: int
    actual_kop: int | None = None
    deadline_at: datetime
    provider_request_id: str | None = None
    billing_period_start: date | None = None


class BudgetSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    project_id: UUID
    period_start: date
    spent_kop: int
    held_kop: int
    eval_spent_kop: int
    eval_held_kop: int
    remaining_operational_kop: int
    warning: bool
    paid_frozen: bool
    active_paid_slots: int
    unresolved_unknown_count: int
