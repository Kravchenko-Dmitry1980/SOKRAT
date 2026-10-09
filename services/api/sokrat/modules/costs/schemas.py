"""Validated internal DTOs for budget reservations and safe snapshots."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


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


class DispatchGrant(BaseModel):
    """Bound internal authorization returned only after BudgetGuard marks dispatching."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    reservation_id: UUID
    project_id: UUID
    actor_id: UUID
    course_id: UUID
    environment: Literal["dev", "staging", "pilot", "eval"]
    purpose: Literal["dialogue", "live_evaluation"]
    provider_id: str = Field(min_length=1, max_length=80)
    model_id: str = Field(min_length=1, max_length=120)
    price_snapshot_id: UUID
    input_token_upper_bound: int = Field(ge=1, le=6000)
    max_output_tokens: int = Field(ge=1, le=700)
    max_reasoning_tokens: int = Field(ge=0, le=700)
    reserve_kop: int = Field(ge=1, le=200)
    consent_id: UUID | None
    deadline_at: datetime
    state: Literal["dispatching"]
    currency: Literal["RUB"]
    input_rub_per_million: Decimal = Field(ge=Decimal("0"))
    output_rub_per_million: Decimal = Field(ge=Decimal("0"))
    reasoning_rub_per_million: Decimal | None = Field(default=None, ge=Decimal("0"))
    reasoning_in_output: bool
    tokenizer_id: str = Field(min_length=1, max_length=120)
    verified_by: UUID
    verified_at: datetime
    expires_at: datetime

    @field_validator(
        "input_rub_per_million",
        "output_rub_per_million",
        "reasoning_rub_per_million",
        mode="before",
    )
    @classmethod
    def prices_must_be_decimal(cls, value: Decimal | None) -> Decimal | None:
        if value is None:
            return None
        if isinstance(value, bool) or isinstance(value, float):
            raise ValueError("provider prices must be exact Decimal values")
        parsed = value if isinstance(value, Decimal) else Decimal(value)
        if not parsed.is_finite() or parsed < 0:
            raise ValueError("provider prices must be finite and nonnegative")
        return parsed

    @field_validator("deadline_at")
    @classmethod
    def deadline_must_be_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("deadline must include a timezone")
        return value

    @model_validator(mode="after")
    def require_verified_price_window(self) -> DispatchGrant:
        for value in (self.verified_at, self.expires_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("price snapshot timestamps must be timezone-aware")
        if self.expires_at <= self.verified_at:
            raise ValueError("price snapshot expires before verification")
        if not any(
            (
                self.input_rub_per_million,
                self.output_rub_per_million,
                self.reasoning_rub_per_million,
            )
        ):
            raise ValueError("price snapshot has no billable dimension")
        return self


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
