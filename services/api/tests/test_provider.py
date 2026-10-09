from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import ValidationError

from sokrat.config import BUDGET_PROJECT_ID, Settings
from sokrat.modules.costs.schemas import DispatchGrant
from sokrat.modules.dialogue.provider import (
    GenerationMessage,
    GenerationRequest,
    GenerationResult,
    ProviderCapabilitySnapshot,
    build_provider,
)

SYNTHETIC_KEY = "synthetic-only-not-a-provider-credential-0001"
MODEL_ID = "synthetic-approved-model"
PROVIDER_ID = "polza"
ROUTE_PROVIDER = "OpenAI"
RESERVATION_ID = UUID("f0bc9323-3f6a-4c82-97a4-82de643c3ccf")
ACTOR_ID = UUID("b8a12a7b-a3d5-457d-aedf-1b3c6e707dc7")
COURSE_ID = UUID("a4f1f928-2acb-45e4-86b1-4f1fadd45e88")
PRICE_SNAPSHOT_ID = UUID("4e5c0b64-8a2e-4a6d-9b5d-19661a140a6c")
JSON_SCHEMA = {
    "name": "answer",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {"answer": {"type": "string"}},
        "required": ["answer"],
        "additionalProperties": False,
    },
}


def make_settings(**overrides) -> Settings:
    values = {
        "_env_file": None,
        "app_env": "test",
        "ai_provider": "polza",
        "paid_ai_enabled": True,
        "external_content_allowed": True,
        "polza_api_key": SYNTHETIC_KEY,
        "model_allowlist": (MODEL_ID,),
        "provider_allowlist": (PROVIDER_ID,),
        "polza_route_allowlist": (ROUTE_PROVIDER,),
    }
    values.update(overrides)
    return Settings(**values)


def make_grant(**overrides) -> DispatchGrant:
    now = datetime.now(UTC)
    values = {
        "reservation_id": RESERVATION_ID,
        "project_id": BUDGET_PROJECT_ID,
        "actor_id": ACTOR_ID,
        "course_id": COURSE_ID,
        "environment": "dev",
        "purpose": "dialogue",
        "provider_id": PROVIDER_ID,
        "model_id": MODEL_ID,
        "price_snapshot_id": PRICE_SNAPSHOT_ID,
        "input_token_upper_bound": 240,
        "max_output_tokens": 321,
        "max_reasoning_tokens": 0,
        "reserve_kop": 40,
        "consent_id": uuid4(),
        "deadline_at": now + timedelta(minutes=1),
        "state": "dispatching",
        "currency": "RUB",
        "input_rub_per_million": Decimal("1.25000000"),
        "output_rub_per_million": Decimal("3.75000000"),
        "reasoning_rub_per_million": None,
        "reasoning_in_output": True,
        "tokenizer_id": "synthetic-tokenizer-v1",
        "verified_by": uuid4(),
        "verified_at": now - timedelta(minutes=5),
        "expires_at": now + timedelta(hours=1),
    }
    values.update(overrides)
    return DispatchGrant(**values)


def make_capability(grant: DispatchGrant, **overrides) -> ProviderCapabilitySnapshot:
    values = {
        "price_snapshot_id": grant.price_snapshot_id,
        "provider_id": grant.provider_id,
        "model_id": grant.model_id,
        "route_provider": ROUTE_PROVIDER,
        "currency": grant.currency,
        "input_rub_per_million": grant.input_rub_per_million,
        "output_rub_per_million": grant.output_rub_per_million,
        "reasoning_rub_per_million": grant.reasoning_rub_per_million,
        "reasoning_in_output": grant.reasoning_in_output,
        "tokenizer_id": grant.tokenizer_id,
        "max_input_tokens": 6000,
        "max_output_tokens": 700,
        "supports_json_schema": True,
        "reasoning_accounting": "included_in_output",
        "verified_by": grant.verified_by,
        "verified_at": grant.verified_at,
        "expires_at": grant.expires_at,
    }
    values.update(overrides)
    return ProviderCapabilitySnapshot(**values)


def make_request(
    *,
    grant: DispatchGrant | None = None,
    capability: ProviderCapabilitySnapshot | None = None,
    content: str = "Объясни, почему выбран этот учебный пример.",
    **overrides,
) -> GenerationRequest:
    dispatch = grant or make_grant()
    approved = capability or make_capability(dispatch)
    values = {
        "dispatch": dispatch,
        "capability": approved,
        "messages": (
            GenerationMessage(role="system", content="Отвечай по переданному учебному фрагменту."),
            GenerationMessage(role="user", content=content),
        ),
        "input_token_upper_bound": dispatch.input_token_upper_bound,
        "max_output_tokens": 321,
        "response_schema": JSON_SCHEMA,
    }
    values.update(overrides)
    return GenerationRequest(**values)


def provider_response(
    *,
    content: str = '{"answer":"synthetic answer"}',
    include_usage: bool = True,
    status_code: int = 200,
) -> httpx.Response:
    body = {
        "id": "synthetic-provider-request-001",
        "model": MODEL_ID,
        "provider": ROUTE_PROVIDER,
        "choices": [{"message": {"content": content}}],
    }
    if include_usage:
        body["usage"] = {
            "prompt_tokens": 240,
            "completion_tokens": 12,
            "total_tokens": 252,
            "cost_rub": 0.0125,
            "cost": 0.0125,
        }
    return httpx.Response(status_code, json=body)


@pytest.mark.asyncio
async def test_polza_sends_only_approved_payload_with_route_and_caps() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return provider_response()

    provider = build_provider(make_settings(), transport=httpx.MockTransport(handler))
    grant = make_grant()
    request = make_request(grant=grant)

    result = await provider.generate(request)
    await provider.aclose()

    assert isinstance(result, GenerationResult)
    assert result.status == "complete"
    assert len(calls) == 1
    sent = calls[0]
    assert str(sent.url) == "https://polza.ai/api/v1/chat/completions"
    assert sent.headers["authorization"] == f"Bearer {SYNTHETIC_KEY}"
    assert sent.extensions["timeout"]["read"] == 60.0
    payload = json.loads(sent.content, parse_float=Decimal)
    assert payload["model"] == MODEL_ID
    assert payload["messages"] == [
        {"role": "system", "content": "Отвечай по переданному учебному фрагменту."},
        {"role": "user", "content": "Объясни, почему выбран этот учебный пример."},
    ]
    assert payload["max_tokens"] == 321
    assert payload["provider"] == {
        "only": [ROUTE_PROVIDER],
        "allow_fallbacks": False,
        "max_price": {
            "prompt": Decimal("1.25000000"),
            "completion": Decimal("3.75000000"),
        },
    }
    assert payload["response_format"]["type"] == "json_schema"
    assert payload["stream"] is False
    assert "tools" not in payload
    serialized = sent.content.decode("utf-8")
    for private_identifier in (str(RESERVATION_ID), str(ACTOR_ID), str(COURSE_ID)):
        assert private_identifier not in serialized
    assert SYNTHETIC_KEY not in serialized
    assert result.usage is not None
    assert result.usage.amount_rub == Decimal("0.0125")
    assert result.usage.amount_rub.as_tuple().exponent == -4


@pytest.mark.asyncio
async def test_disabled_provider_makes_zero_network_calls() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return provider_response()

    provider = build_provider(Settings(_env_file=None), transport=httpx.MockTransport(handler))
    result = await provider.generate(make_request())

    assert result.status == "disabled"
    assert result.error_code == "ai_disabled"
    assert calls == 0


@pytest.mark.asyncio
async def test_polza_switch_off_makes_zero_network_calls() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return provider_response()

    provider = build_provider(
        make_settings(paid_ai_enabled=False), transport=httpx.MockTransport(handler)
    )
    result = await provider.generate(make_request())
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.error_code == "ai_disabled"
    assert result.dispatched is False
    assert calls == 0


def test_generation_request_rejects_full_book_and_user_identifier_fields() -> None:
    with pytest.raises(ValidationError):
        make_request(
            full_book="SYNTHETIC_FULL_BOOK_MUST_NOT_ENTER_PROVIDER_REQUEST",
            user_id=ACTOR_ID,
            book_edition_id=uuid4(),
        )


@pytest.mark.asyncio
async def test_deterministic_provider_is_explicitly_synthetic_and_non_billable() -> None:
    provider = build_provider(
        Settings(_env_file=None, app_env="test", ai_provider="deterministic"),
    )

    result = await provider.generate(make_request(dispatch=None, capability=None))

    assert result.status == "complete"
    assert result.synthetic is True
    assert result.usage is None
    assert result.provider_id == "deterministic"
    assert "SYNTHETIC TEST ONLY" in (result.content or "")


@pytest.mark.parametrize(
    "settings_overrides",
    [
        {"app_env": "development"},
        {"app_env": "test", "paid_ai_enabled": True},
    ],
)
def test_deterministic_provider_rejected_outside_synthetic_test_mode(settings_overrides) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ai_provider="deterministic", **settings_overrides)


@pytest.mark.parametrize(
    "base_url",
    [
        "https://attacker.example/api/v1",
        "http://polza.ai/api/v1",
        "https://polza.ai:8443/api/v1",
        "https://polza.ai/custom",
    ],
)
def test_polza_base_url_rejects_noncanonical_origins(base_url: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ai_provider="polza", polza_base_url=base_url)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("grant_overrides", "settings_overrides"),
    [
        ({"model_id": "not-allowlisted"}, {}),
        ({"provider_id": "not-allowlisted"}, {}),
        ({}, {"external_content_allowed": False}),
        ({"consent_id": None}, {}),
    ],
)
async def test_unapproved_dispatch_fails_before_network(
    grant_overrides: dict,
    settings_overrides: dict,
) -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return provider_response()

    settings = make_settings(**settings_overrides)
    provider = build_provider(settings, transport=httpx.MockTransport(handler))
    grant = make_grant(**grant_overrides)

    result = await provider.generate(make_request(grant=grant))
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.dispatched is False
    assert calls == 0


@pytest.mark.asyncio
async def test_unapproved_polza_route_fails_before_network() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return provider_response()

    provider = build_provider(make_settings(), transport=httpx.MockTransport(handler))
    grant = make_grant()
    capability = make_capability(grant, route_provider="Unapproved Route")

    result = await provider.generate(make_request(grant=grant, capability=capability))
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.error_code == "route_provider_not_allowlisted"
    assert result.dispatched is False
    assert calls == 0


@pytest.mark.asyncio
async def test_unqualified_separate_reasoning_cost_fails_before_network() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return provider_response()

    provider = build_provider(make_settings(), transport=httpx.MockTransport(handler))
    grant = make_grant(
        reasoning_in_output=False,
        reasoning_rub_per_million=Decimal("9.00000000"),
    )
    capability = make_capability(
        grant,
        reasoning_accounting="unqualified",
    )

    result = await provider.generate(make_request(grant=grant, capability=capability))
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.error_code == "reasoning_limit_not_qualified"
    assert result.dispatched is False
    assert calls == 0


@pytest.mark.asyncio
async def test_invalid_local_payload_fails_before_network_without_leaking_exception() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return provider_response()

    provider = build_provider(make_settings(), transport=httpx.MockTransport(handler))
    request = make_request(
        response_schema={
            "name": "answer",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {"score": {"type": "number", "minimum": 0.5}},
                "required": ["score"],
                "additionalProperties": False,
            },
        }
    )

    result = await provider.generate(request)
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.error_code == "invalid_provider_request"
    assert result.dispatched is False
    assert calls == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "grant_overrides",
    [
        {"project_id": uuid4()},
        {"max_output_tokens": 200},
        {"price_snapshot_id": uuid4()},
    ],
)
async def test_request_must_match_dispatch_grant_and_verified_snapshot(grant_overrides) -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return provider_response()

    provider = build_provider(make_settings(), transport=httpx.MockTransport(handler))
    grant = make_grant(**grant_overrides)
    capability = make_capability(make_grant()) if "price_snapshot_id" in grant_overrides else None

    result = await provider.generate(make_request(grant=grant, capability=capability))
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.dispatched is False
    assert calls == 0


def test_only_budget_guard_dispatching_state_can_become_a_grant() -> None:
    with pytest.raises(ValidationError):
        make_grant(state="reserved")


@pytest.mark.asyncio
async def test_expired_capability_fails_closed_without_network() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return provider_response()

    provider = build_provider(make_settings(), transport=httpx.MockTransport(handler))
    grant = make_grant()
    snapshot = make_capability(
        grant,
        verified_at=datetime.now(UTC) - timedelta(days=2),
        expires_at=datetime.now(UTC) - timedelta(days=1),
    )

    result = await provider.generate(make_request(grant=grant, capability=snapshot))
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.dispatched is False
    assert calls == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "capability_overrides",
    [
        {"input_rub_per_million": Decimal("0.0001")},
        {"output_rub_per_million": Decimal("0.0001")},
        {"verified_by": uuid4()},
    ],
)
async def test_capability_price_must_match_budget_guard_grant(capability_overrides) -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return provider_response()

    provider = build_provider(make_settings(), transport=httpx.MockTransport(handler))
    grant = make_grant()
    capability = make_capability(grant, **capability_overrides)
    result = await provider.generate(make_request(grant=grant, capability=capability))
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.error_code == "provider_snapshot_mismatch"
    assert result.dispatched is False
    assert calls == 0


@pytest.mark.asyncio
async def test_invalid_json_output_is_unavailable_without_paid_repair_retry() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return provider_response(content="not valid JSON")

    provider = build_provider(make_settings(), transport=httpx.MockTransport(handler))
    result = await provider.generate(make_request())
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.error_code == "invalid_provider_output"
    assert result.dispatched is True
    assert result.content is None
    assert result.usage is not None
    assert calls == 1


@pytest.mark.asyncio
async def test_missing_usage_hides_answer_and_leaves_charge_unknown() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return provider_response(include_usage=False)

    provider = build_provider(make_settings(), transport=httpx.MockTransport(handler))
    result = await provider.generate(make_request())
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.error_code == "usage_unknown"
    assert result.dispatched is True
    assert result.content is None
    assert result.usage is None
    assert calls == 1


@pytest.mark.asyncio
async def test_duplicate_usage_fields_are_ambiguous_and_leave_charge_unknown() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            content=(
                b'{"id":"synthetic-request","model":"synthetic-approved-model",'
                b'"provider":"OpenAI","choices":[{"message":{"content":"{\\"answer\\":\\"ok\\"}"}}],'
                b'"usage":{"prompt_tokens":4,"completion_tokens":2,"total_tokens":6,'
                b'"cost_rub":0.01,"cost_rub":0.02}}'
            ),
            request=request,
        )

    provider = build_provider(make_settings(), transport=httpx.MockTransport(handler))
    result = await provider.generate(make_request())
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.error_code == "usage_unknown"
    assert result.content is None
    assert result.usage is None
    assert calls == 1


@pytest.mark.asyncio
async def test_conflicting_cost_aliases_leave_charge_unknown() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        body = provider_response().json()
        body["usage"]["cost"] = 0.02
        return httpx.Response(200, json=body, request=request)

    provider = build_provider(make_settings(), transport=httpx.MockTransport(handler))
    result = await provider.generate(make_request())
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.error_code == "usage_unknown"
    assert result.content is None
    assert result.usage is None
    assert calls == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["http_429", "timeout"])
async def test_ambiguous_provider_failure_is_never_retried(failure: str) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if failure == "http_429":
            return httpx.Response(429, request=request)
        raise httpx.ReadTimeout("synthetic timeout containing a bearer token", request=request)

    provider = build_provider(make_settings(), transport=httpx.MockTransport(handler))
    result = await provider.generate(make_request())
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.error_code == "usage_unknown"
    assert result.dispatched is True
    assert result.content is None
    assert result.usage is None
    assert calls == 1
    assert SYNTHETIC_KEY not in repr(result)
    assert "bearer token" not in repr(result).lower()


@pytest.mark.asyncio
async def test_provider_response_model_and_route_must_match_snapshot() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "id": "synthetic-mismatch-request",
                "model": "different-model",
                "provider": "Different Route",
                "choices": [{"message": {"content": '{"answer":"untrusted"}'}}],
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 2,
                    "total_tokens": 12,
                    "cost_rub": 0.01,
                },
            },
            request=request,
        )

    provider = build_provider(make_settings(), transport=httpx.MockTransport(handler))
    result = await provider.generate(make_request())
    await provider.aclose()

    assert result.status == "unavailable"
    assert result.error_code == "provider_snapshot_mismatch"
    assert result.content is None
    assert result.dispatched is True
    assert calls == 1
