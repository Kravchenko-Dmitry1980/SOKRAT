from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from sokrat.config import Settings

ROOT = Path(__file__).resolve().parents[3]


def test_defaults_keep_paid_and_external_work_disabled() -> None:
    settings = Settings(_env_file=None)

    assert settings.ai_provider == "disabled"
    assert settings.paid_ai_enabled is False
    assert settings.external_content_allowed is False
    assert settings.payments_enabled is False
    assert settings.voice_enabled is False
    assert settings.telemetry_enabled is False
    assert settings.monthly_cap_rub == Decimal("1000")
    assert settings.warning_rub == Decimal("800")
    assert settings.operational_stop_rub == Decimal("900")
    assert settings.max_request_rub == Decimal("2")
    assert settings.paid_concurrency == 2
    assert settings.api_port == 8100


def test_example_environment_loads_as_safe_synthetic_defaults() -> None:
    settings = Settings(_env_file=ROOT / ".env.example")

    assert settings.app_env == "development"
    assert settings.paid_ai_enabled is False
    assert settings.external_content_allowed is False
    assert settings.ai_provider == "disabled"
    assert settings.model_allowlist == ()
    assert settings.provider_allowlist == ()


def test_production_rejects_missing_database_and_secrets() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production")


def test_production_accepts_postgres_and_strong_local_secrets() -> None:
    settings = Settings(
        _env_file=None,
        app_env="production",
        database_url="postgresql+psycopg://sokrat:local-only@db/sokrat",
        session_secret="s" * 32,
        token_pepper="p" * 32,
        public_base_url="https://sokrat.example",
    )

    assert settings.app_env == "production"
    assert settings.database_url is not None


def test_validation_error_does_not_render_secret_values() -> None:
    sentinel = "never-render-this-session-secret-1234567890"
    with pytest.raises(ValidationError) as error:
        Settings(
            _env_file=None,
            app_env="production",
            session_secret=sentinel,
            token_pepper="p" * 32,
            public_base_url="https://sokrat.example",
        )

    assert sentinel not in str(error.value)


def test_budget_cannot_exceed_project_hard_caps() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, monthly_cap_rub=Decimal("1000.01"))
    with pytest.raises(ValidationError):
        Settings(_env_file=None, operational_stop_rub=Decimal("900.01"))
    with pytest.raises(ValidationError):
        Settings(_env_file=None, max_request_rub=Decimal("2.01"))


def test_budget_thresholds_must_be_monotonic() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            warning_rub=Decimal("900"),
            operational_stop_rub=Decimal("900"),
        )


def test_enabled_paid_provider_requires_credential_and_allowlists() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ai_provider="polza", paid_ai_enabled=True)


def test_explicit_paid_configuration_requires_all_allowlists() -> None:
    settings = Settings(
        _env_file=None,
        ai_provider="polza",
        paid_ai_enabled=True,
        polza_api_key="configured-local-key",
        model_allowlist="model-a, model-b,model-a",
        provider_allowlist="vendor-x",
        polza_route_allowlist="OpenAI",
    )

    assert settings.model_allowlist == ("model-a", "model-b")
    assert settings.provider_allowlist == ("vendor-x",)
    assert settings.polza_route_allowlist == ("OpenAI",)


def test_paid_configuration_rejects_missing_exact_polza_route_allowlist() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            ai_provider="polza",
            paid_ai_enabled=True,
            polza_api_key="synthetic-only-test-credential",
            model_allowlist=("model-a",),
            provider_allowlist=("polza",),
        )


def test_secret_values_are_not_rendered_in_settings_repr() -> None:
    sentinel = "do-not-print-this-session-secret-1234567890"
    settings = Settings(_env_file=None, session_secret=sentinel)

    assert sentinel not in repr(settings)
