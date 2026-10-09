"""Explicit test-only response fixture; never contacts a network or creates usage."""

from __future__ import annotations

import json

from .provider import GenerationRequest, GenerationResult


class DeterministicProvider:
    async def generate(self, request: GenerationRequest) -> GenerationResult:
        del request
        content = json.dumps(
            {"answer": "SYNTHETIC TEST ONLY: no model inference was performed."},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return GenerationResult(
            status="complete",
            content=content,
            provider_id="deterministic",
            dispatched=False,
            synthetic=True,
        )

    async def aclose(self) -> None:
        return None
