"""Fail-closed application settings loaded from the project-local `.env` file."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
# One server-resolved ledger identity; requests cannot select a separate budget scope.
BUDGET_PROJECT_ID = UUID("7f8198fc-75e9-4c3f-8a01-3d7ab6fc64c3")


def _csv_tuple(value: Any) -> tuple[str, ...]:
    if value is None or value == "":
        return ()
    if isinstance(value, str):
        values = value.split(",")
    elif isinstance(value, (tuple, list)):
        values = value
    else:
        raise ValueError("must be a comma-separated list")
    return tuple(dict.fromkeys(item.strip() for item in values if str(item).strip()))


class Settings(BaseSettings):
    """Validated SOKRAT runtime settings with paid capabilities disabled by default."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        env_prefix="SOKRAT_",
        env_ignore_empty=True,
        case_sensitive=False,
        extra="ignore",
        hide_input_in_errors=True,
        populate_by_name=True,
        validate_default=True,
    )

    app_env: Literal["development", "test", "staging", "production"] = Field(
        default="development", validation_alias="SOKRAT_ENV"
    )
    web_port: int = Field(default=3100, ge=1, le=65535)
    api_port: int = Field(default=8100, ge=1, le=65535)
    db_port: int = Field(default=55432, ge=1, le=65535)
    local_origin: AnyHttpUrl = "http://127.0.0.1:3100"
    public_base_url: AnyHttpUrl | None = None
    book_path: str = "/books/ai-dentistry"
    storage_root: Path = Path(".private/storage")

    database_url: SecretStr | None = Field(default=None, repr=False)
    db_password: SecretStr | None = Field(default=None, repr=False)
    session_secret: SecretStr | None = Field(default=None, repr=False)
    token_pepper: SecretStr | None = Field(default=None, repr=False)

    ai_provider: Literal["disabled", "deterministic", "polza"] = "disabled"
    paid_ai_enabled: bool = False
    external_content_allowed: bool = False
    polza_base_url: AnyHttpUrl = Field(
        default="https://polza.ai/api/v1", validation_alias="POLZA_BASE_URL"
    )
    polza_api_key: SecretStr | None = Field(
        default=None, validation_alias="POLZA_API_KEY", repr=False
    )
    model_allowlist: Annotated[tuple[str, ...], NoDecode] = ()
    provider_allowlist: Annotated[tuple[str, ...], NoDecode] = ()
    polza_route_allowlist: Annotated[tuple[str, ...], NoDecode] = ()

    monthly_cap_rub: Decimal = Field(default=Decimal("1000"), gt=Decimal("0"), le=Decimal("1000"))
    warning_rub: Decimal = Field(default=Decimal("800"), gt=Decimal("0"), le=Decimal("800"))
    operational_stop_rub: Decimal = Field(
        default=Decimal("900"), gt=Decimal("0"), le=Decimal("900")
    )
    budget_timezone: str = "Europe/Moscow"
    paid_concurrency: int = Field(default=2, ge=1, le=2)
    live_eval_cap_rub: Decimal = Field(default=Decimal("50"), gt=Decimal("0"), le=Decimal("50"))
    price_max_age_hours: int = Field(default=24, ge=1, le=24)
    max_input_tokens: int = Field(default=6000, ge=1, le=6000)
    max_output_tokens: int = Field(default=700, ge=1, le=700)
    max_request_rub: Decimal = Field(default=Decimal("2"), gt=Decimal("0"), le=Decimal("2"))
    payments_enabled: bool = False
    voice_enabled: bool = False
    telemetry_enabled: bool = False

    @field_validator(
        "model_allowlist",
        "provider_allowlist",
        "polza_route_allowlist",
        mode="before",
    )
    @classmethod
    def parse_allowlists(cls, value: Any) -> tuple[str, ...]:
        return _csv_tuple(value)

    @field_validator("budget_timezone")
    @classmethod
    def require_project_budget_timezone(cls, value: str) -> str:
        if value != "Europe/Moscow":
            raise ValueError("SOKRAT budget timezone is fixed to Europe/Moscow")
        return value

    @field_validator("book_path")
    @classmethod
    def require_safe_book_path(cls, value: str) -> str:
        if not value.startswith("/") or value.startswith("//") or ".." in value.split("/"):
            raise ValueError("book path must be a single-rooted application path")
        return value

    @model_validator(mode="after")
    def validate_security_and_budget(self) -> Settings:
        if not self.warning_rub < self.operational_stop_rub < self.monthly_cap_rub:
            raise ValueError("budget thresholds must satisfy warning < stop < monthly cap")

        if self.ai_provider == "disabled" and self.paid_ai_enabled:
            raise ValueError("paid AI cannot be enabled while the provider is disabled")

        if self.ai_provider == "deterministic" and (self.app_env != "test" or self.paid_ai_enabled):
            raise ValueError("deterministic generation is allowed only in non-paid test mode")

        if self.ai_provider == "polza":
            if (
                self.polza_base_url.scheme != "https"
                or self.polza_base_url.host != "polza.ai"
                or self.polza_base_url.port not in (None, 443)
                or self.polza_base_url.path.rstrip("/") != "/api/v1"
                or self.polza_base_url.query is not None
                or self.polza_base_url.fragment is not None
                or self.polza_base_url.username is not None
                or self.polza_base_url.password is not None
            ):
                raise ValueError("Polza base URL must use the fixed HTTPS Polza origin")

        if self.paid_ai_enabled:
            if self.ai_provider != "polza":
                raise ValueError("paid AI requires an explicitly supported provider")
            if not self.polza_api_key or not self.polza_api_key.get_secret_value().strip():
                raise ValueError("paid AI requires a configured provider credential")
            if (
                not self.model_allowlist
                or not self.provider_allowlist
                or not self.polza_route_allowlist
            ):
                raise ValueError("paid AI requires model, gateway, and Polza route allowlists")
        if self.app_env == "production":
            if not self.database_url or not self.database_url.get_secret_value().strip():
                raise ValueError("production requires a database URL")
            if not self.database_url.get_secret_value().startswith(
                ("postgresql+psycopg://", "postgresql://")
            ):
                raise ValueError("production database URL must target PostgreSQL")
            if not self.session_secret or len(self.session_secret.get_secret_value()) < 32:
                raise ValueError("production requires a session secret with at least 32 characters")
            if not self.token_pepper or len(self.token_pepper.get_secret_value()) < 32:
                raise ValueError("production requires a token pepper with at least 32 characters")
            if not self.public_base_url or self.public_base_url.scheme != "https":
                raise ValueError("production requires a public HTTPS base URL")

        return self
