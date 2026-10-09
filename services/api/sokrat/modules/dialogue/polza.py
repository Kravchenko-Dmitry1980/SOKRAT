"""Polza Chat Completions adapter with one-shot dispatch and content-free failures."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx

from ...config import BUDGET_PROJECT_ID, Settings
from .provider import (
    POLZA_PROVIDER_ID,
    GenerationRequest,
    GenerationResult,
    VerifiedUsage,
    _unavailable,
)

POLZA_CHAT_COMPLETIONS_URL = "https://polza.ai/api/v1/chat/completions"
POLZA_TIMEOUT_SECONDS = 60.0


class PolzaProvider:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        if transport is None:
            transport = httpx.AsyncHTTPTransport(retries=0)
        self._client = httpx.AsyncClient(
            transport=transport,
            timeout=httpx.Timeout(POLZA_TIMEOUT_SECONDS),
            follow_redirects=False,
        )

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        denial = self._preflight(request)
        if denial:
            return _unavailable(denial, provider_id=POLZA_PROVIDER_ID, dispatched=False)

        dispatch = request.dispatch
        capability = request.capability
        if dispatch is None or capability is None:  # guarded by _preflight; narrows types
            return _unavailable(
                "dispatch_grant_missing", provider_id=POLZA_PROVIDER_ID, dispatched=False
            )

        secret = self._settings.polza_api_key
        if secret is None:  # guarded by _preflight
            return _unavailable(
                "provider_key_missing", provider_id=POLZA_PROVIDER_ID, dispatched=False
            )

        payload: dict[str, Any] = {
            "model": dispatch.model_id,
            "messages": [message.model_dump() for message in request.messages],
            "max_tokens": request.max_output_tokens,
            "stream": False,
            "provider": {
                "only": [capability.route_provider],
                "allow_fallbacks": False,
                "max_price": {
                    "prompt": dispatch.input_rub_per_million,
                    "completion": dispatch.output_rub_per_million,
                },
            },
        }
        if capability.supports_json_schema and request.response_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": request.response_schema,
            }
        else:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {secret.get_secret_value()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        try:
            body = _json_dumps_exact(payload).encode("utf-8")
        except (TypeError, ValueError):
            return _unavailable(
                "invalid_provider_request", provider_id=POLZA_PROVIDER_ID, dispatched=False
            )
        try:
            response = await self._client.post(
                POLZA_CHAT_COMPLETIONS_URL,
                headers=headers,
                content=body,
            )
        except httpx.RequestError:
            # Dispatch may have reached the provider. Never log or expose the exception/request.
            return _unavailable("usage_unknown", provider_id=POLZA_PROVIDER_ID)

        if response.status_code < 200 or response.status_code >= 300:
            return _unavailable("usage_unknown", provider_id=POLZA_PROVIDER_ID)

        document = _decode_provider_json(response.content)
        if document is None:
            return _unavailable("usage_unknown", provider_id=POLZA_PROVIDER_ID)

        usage = _verified_usage(document)
        if usage is None:
            return _unavailable("usage_unknown", provider_id=POLZA_PROVIDER_ID)
        if (
            usage.provider_id != dispatch.provider_id
            or usage.model_id != dispatch.model_id
            or usage.route_provider != capability.route_provider
        ):
            # A mismatched route or model cannot be reconciled against this reservation.
            return _unavailable(
                "provider_snapshot_mismatch",
                provider_id=POLZA_PROVIDER_ID,
                model_id=usage.model_id,
                usage=None,
            )

        content = _message_content(document)
        if content is None or not _is_json_object(content):
            return _unavailable(
                "invalid_provider_output",
                provider_id=POLZA_PROVIDER_ID,
                model_id=dispatch.model_id,
                usage=usage,
            )

        return GenerationResult(
            status="complete",
            content=content,
            usage=usage,
            provider_id=POLZA_PROVIDER_ID,
            model_id=dispatch.model_id,
            dispatched=True,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _preflight(self, request: GenerationRequest) -> str | None:
        settings = self._settings
        if settings.ai_provider != POLZA_PROVIDER_ID or not settings.paid_ai_enabled:
            return "ai_disabled"
        if not settings.external_content_allowed:
            return "external_content_disabled"
        if settings.polza_api_key is None or not settings.polza_api_key.get_secret_value().strip():
            return "provider_key_missing"
        if request.dispatch is None or request.capability is None:
            return "dispatch_grant_missing"

        dispatch = request.dispatch
        capability = request.capability
        now = datetime.now(UTC)
        verified_at = capability.verified_at.astimezone(UTC)
        expires_at = capability.expires_at.astimezone(UTC)
        deadline_at = dispatch.deadline_at.astimezone(UTC)
        if dispatch.state != "dispatching":
            return "dispatch_not_authorized"
        if dispatch.project_id != BUDGET_PROJECT_ID:
            return "budget_project_mismatch"
        if deadline_at <= now:
            return "dispatch_expired"
        if dispatch.consent_id is None:
            return "content_consent_missing"
        if dispatch.provider_id != settings.ai_provider:
            return "provider_not_enabled"
        if dispatch.provider_id not in settings.provider_allowlist:
            return "provider_not_allowlisted"
        if dispatch.model_id not in settings.model_allowlist:
            return "model_not_allowlisted"
        if capability.route_provider not in settings.polza_route_allowlist:
            return "route_provider_not_allowlisted"
        if (
            capability.price_snapshot_id != dispatch.price_snapshot_id
            or capability.provider_id != dispatch.provider_id
            or capability.model_id != dispatch.model_id
            or capability.currency != dispatch.currency
            or capability.input_rub_per_million != dispatch.input_rub_per_million
            or capability.output_rub_per_million != dispatch.output_rub_per_million
            or capability.reasoning_rub_per_million != dispatch.reasoning_rub_per_million
            or capability.reasoning_in_output != dispatch.reasoning_in_output
            or capability.tokenizer_id != dispatch.tokenizer_id
            or capability.verified_by != dispatch.verified_by
            or capability.verified_at.astimezone(UTC) != dispatch.verified_at.astimezone(UTC)
            or capability.expires_at.astimezone(UTC) != dispatch.expires_at.astimezone(UTC)
        ):
            return "provider_snapshot_mismatch"
        if (
            capability.reasoning_accounting != "included_in_output"
            or not dispatch.reasoning_in_output
        ):
            return "reasoning_limit_not_qualified"
        if (
            verified_at > now
            or expires_at <= now
            or now - verified_at > timedelta(hours=min(settings.price_max_age_hours, 24))
        ):
            return "provider_snapshot_expired"
        if request.input_token_upper_bound > min(
            dispatch.input_token_upper_bound,
            capability.max_input_tokens,
            settings.max_input_tokens,
        ):
            return "input_limit_exceeded"
        if request.max_output_tokens > min(
            dispatch.max_output_tokens,
            capability.max_output_tokens,
            settings.max_output_tokens,
        ):
            return "output_limit_exceeded"
        if request.response_schema is not None and not capability.supports_json_schema:
            return "structured_output_not_qualified"
        return None


def _json_dumps_exact(value: Any) -> str:
    """Serialize JSON while keeping Decimal values numeric and exact."""

    if value is None or isinstance(value, bool):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, int):
        return str(value)
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("non-finite Decimal is not valid JSON")
        return format(value, "f")
    if isinstance(value, float):
        raise TypeError("binary floats are not valid in provider request JSON")
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(_json_dumps_exact(item) for item in value) + "]"
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise TypeError("provider request JSON keys must be strings")
        pairs = (
            _json_dumps_exact(key) + ":" + _json_dumps_exact(item) for key, item in value.items()
        )
        return "{" + ",".join(pairs) + "}"
    raise TypeError("unsupported provider request JSON value")


def _decode_provider_json(body: bytes) -> dict[str, Any] | None:
    try:
        decoded = body.decode("utf-8")
        value = json.loads(
            decoded,
            parse_float=Decimal,
            parse_constant=lambda token: (_ for _ in ()).throw(ValueError(token)),
            object_pairs_hook=_unique_object,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _message_content(document: dict[str, Any]) -> str | None:
    choices = document.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return None
    message = choices[0].get("message")
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    return content if isinstance(content, str) and content.strip() else None


def _is_json_object(content: str) -> bool:
    try:
        parsed = json.loads(
            content,
            parse_constant=lambda token: (_ for _ in ()).throw(ValueError(token)),
            object_pairs_hook=_unique_object,
        )
    except (json.JSONDecodeError, ValueError):
        return False
    return isinstance(parsed, dict)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _verified_usage(document: dict[str, Any]) -> VerifiedUsage | None:
    usage_document = document.get("usage")
    if not isinstance(usage_document, dict):
        return None
    raw_cost = usage_document.get("cost_rub")
    alias_cost = usage_document.get("cost")
    if raw_cost is None:
        raw_cost = alias_cost
    elif alias_cost is not None and alias_cost != raw_cost:
        return None
    if isinstance(raw_cost, bool) or isinstance(raw_cost, float):
        return None
    try:
        amount = raw_cost if isinstance(raw_cost, Decimal) else Decimal(raw_cost)
    except (TypeError, ValueError, ArithmeticError):
        return None
    if not amount.is_finite() or amount < 0:
        return None

    prompt_tokens = usage_document.get("prompt_tokens")
    completion_tokens = usage_document.get("completion_tokens")
    total_tokens = usage_document.get("total_tokens")
    if any(
        isinstance(value, bool) or not isinstance(value, int)
        for value in (prompt_tokens, completion_tokens, total_tokens)
    ):
        return None

    request_id = document.get("id")
    model_id = document.get("model")
    route_provider = document.get("provider")
    if not all(
        isinstance(value, str) and value.strip() for value in (request_id, model_id, route_provider)
    ):
        return None
    if len(request_id) > 180 or len(model_id) > 120 or len(route_provider) > 120:
        return None

    try:
        return VerifiedUsage(
            amount_rub=amount,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            provider_request_id=request_id,
            provider_id=POLZA_PROVIDER_ID,
            model_id=model_id,
            route_provider=route_provider,
        )
    except (TypeError, ValueError):
        return None
