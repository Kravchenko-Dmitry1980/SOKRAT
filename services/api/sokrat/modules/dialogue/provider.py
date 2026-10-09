"""Shared DTOs and fail-closed provider factory for dialogue generation."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal, Protocol
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ...config import Settings
from ..costs.schemas import DispatchGrant

POLZA_PROVIDER_ID = "polza"


class GenerationMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=30_000)


class ProviderCapabilitySnapshot(BaseModel):
    """Admin-verified, short-lived model price/capability evidence for one dispatch."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    price_snapshot_id: UUID
    provider_id: str = Field(min_length=1, max_length=80)
    model_id: str = Field(min_length=1, max_length=120)
    route_provider: str = Field(min_length=1, max_length=120)
    currency: Literal["RUB"]
    input_rub_per_million: Decimal = Field(ge=Decimal("0"))
    output_rub_per_million: Decimal = Field(ge=Decimal("0"))
    reasoning_rub_per_million: Decimal | None = Field(default=None, ge=Decimal("0"))
    reasoning_in_output: bool
    tokenizer_id: str = Field(min_length=1, max_length=120)
    max_input_tokens: int = Field(ge=1, le=6000)
    max_output_tokens: int = Field(ge=1, le=700)
    supports_json_schema: bool
    reasoning_accounting: Literal["included_in_output", "unqualified"]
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
    def prices_must_be_decimal(cls, value: Any) -> Decimal | None:
        if value is None:
            return None
        if isinstance(value, bool) or isinstance(value, float):
            raise ValueError("provider prices must be exact Decimal values")
        try:
            parsed = value if isinstance(value, Decimal) else Decimal(value)
        except (TypeError, ValueError, ArithmeticError) as exc:
            raise ValueError("provider prices must be exact Decimal values") from exc
        if not parsed.is_finite() or parsed < 0:
            raise ValueError("provider prices must be finite and nonnegative")
        return parsed

    @model_validator(mode="after")
    def require_valid_window(self) -> ProviderCapabilitySnapshot:
        for value in (self.verified_at, self.expires_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("provider capability timestamps must be timezone-aware")
        if self.expires_at <= self.verified_at:
            raise ValueError("provider capability expires before verification")
        if not any((self.input_rub_per_million, self.output_rub_per_million)):
            raise ValueError("provider price snapshot has no billable token dimension")
        return self


class GenerationRequest(BaseModel):
    """Bound prompt and approved dispatch metadata; IDs never enter the wire payload."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    messages: tuple[GenerationMessage, ...] = Field(min_length=1, max_length=40)
    input_token_upper_bound: int = Field(ge=1, le=6000)
    max_output_tokens: int = Field(ge=1, le=700)
    response_schema: dict[str, Any] | None = None
    dispatch: DispatchGrant | None = None
    capability: ProviderCapabilitySnapshot | None = None

    @model_validator(mode="after")
    def require_user_message(self) -> GenerationRequest:
        if not any(message.role == "user" for message in self.messages):
            raise ValueError("generation requires a user message")
        return self


class VerifiedUsage(BaseModel):
    """Usage values parsed from the provider response without binary-float conversion."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    amount_rub: Decimal = Field(ge=Decimal("0"))
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    provider_request_id: str = Field(min_length=1, max_length=180)
    provider_id: str = Field(min_length=1, max_length=80)
    model_id: str = Field(min_length=1, max_length=120)
    route_provider: str = Field(min_length=1, max_length=120)

    @field_validator("amount_rub", mode="before")
    @classmethod
    def amount_must_be_decimal(cls, value: Any) -> Decimal:
        if isinstance(value, bool) or isinstance(value, float):
            raise ValueError("provider cost must be an exact Decimal")
        try:
            parsed = value if isinstance(value, Decimal) else Decimal(value)
        except (TypeError, ValueError, ArithmeticError) as exc:
            raise ValueError("provider cost must be an exact Decimal") from exc
        if not parsed.is_finite() or parsed < 0:
            raise ValueError("provider cost must be finite and nonnegative")
        return parsed

    @model_validator(mode="after")
    def token_total_must_match(self) -> VerifiedUsage:
        if self.total_tokens != self.prompt_tokens + self.completion_tokens:
            raise ValueError("provider token totals do not reconcile")
        return self


class GenerationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["complete", "disabled", "unavailable"]
    content: str | None = None
    usage: VerifiedUsage | None = None
    error_code: str | None = None
    provider_id: str
    model_id: str | None = None
    dispatched: bool
    synthetic: bool = False

    @model_validator(mode="after")
    def require_honest_result_state(self) -> GenerationResult:
        if self.status == "complete" and not self.content:
            raise ValueError("complete generation requires content")
        if self.status != "complete" and self.content is not None:
            raise ValueError("unavailable generation cannot expose content")
        if self.synthetic and self.dispatched:
            raise ValueError("synthetic generation cannot be dispatched externally")
        return self


class GenerationProvider(Protocol):
    async def generate(self, request: GenerationRequest) -> GenerationResult: ...

    async def aclose(self) -> None: ...


class DisabledProvider:
    async def generate(self, request: GenerationRequest) -> GenerationResult:
        del request
        return GenerationResult(
            status="disabled",
            error_code="ai_disabled",
            provider_id="disabled",
            dispatched=False,
        )

    async def aclose(self) -> None:
        return None


def build_provider(
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> GenerationProvider:
    if settings.ai_provider == "disabled":
        return DisabledProvider()
    if settings.ai_provider == "deterministic":
        if settings.app_env != "test" or settings.paid_ai_enabled:
            raise ValueError("deterministic generation is allowed only in non-paid test mode")
        from .deterministic import DeterministicProvider

        return DeterministicProvider()
    if settings.ai_provider == POLZA_PROVIDER_ID:
        from .polza import PolzaProvider

        return PolzaProvider(settings, transport=transport)
    raise ValueError("configured generation provider is unsupported")


def _unavailable(
    error_code: str,
    *,
    provider_id: str,
    dispatched: bool = True,
    model_id: str | None = None,
    usage: VerifiedUsage | None = None,
) -> GenerationResult:
    return GenerationResult(
        status="unavailable",
        error_code=error_code,
        provider_id=provider_id,
        model_id=model_id,
        usage=usage,
        dispatched=dispatched,
    )
