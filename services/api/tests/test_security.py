"""Cross-route authorization, public-boundary, and synthetic concurrency checks."""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack

import httpx
import pytest
from test_retrieval import RetrievalTestEnv, authenticated_client

pytest_plugins = ("test_retrieval",)

PUBLIC_OPERATIONS = {
    ("get", "/health"),
    ("get", "/auth/csrf"),
    ("post", "/auth/login"),
    ("post", "/auth/accept-invite"),
    ("post", "/auth/reset-password"),
    ("get", "/books/{slug}"),
}
UUID_PLACEHOLDER = "00000000-0000-4000-8000-0000000000a1"


def _path_for_unauthenticated_probe(path_template: str) -> str:
    result = path_template
    for name in ("id", "resource_id", "edition_id", "course_id", "lesson_id"):
        result = result.replace("{" + name + "}", UUID_PLACEHOLDER)
    result = result.replace("{slug}", "synthetic-security-probe")
    if "{" in result or "}" in result:
        raise AssertionError("Authorization matrix contains an unsupported path parameter.")
    return result


def test_openapi_authorization_matrix_has_only_explicit_public_operations(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    schema = retrieval_schema.app.openapi()
    operations: set[tuple[str, str]] = set()
    for path, path_item in schema["paths"].items():
        for method, operation in path_item.items():
            if method not in {"get", "head", "post", "put", "patch", "delete"}:
                continue
            key = (method, path)
            operations.add(key)
            effective_security = operation.get("security", schema.get("security", []))
            if key in PUBLIC_OPERATIONS:
                assert effective_security == [], (
                    f"Unexpected public security contract for {method} {path}"
                )
            else:
                assert any("session" in requirement for requirement in effective_security), (
                    f"Protected operation lacks session security: {method} {path}"
                )

    assert operations
    assert operations - PUBLIC_OPERATIONS
    assert PUBLIC_OPERATIONS <= operations


@pytest.mark.anyio
async def test_every_protected_route_rejects_a_request_without_a_session(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    app = retrieval_schema.app
    schema = app.openapi()
    server_prefix = schema.get("servers", [{"url": "/api/v1"}])[0]["url"].rstrip("/")
    protected = [
        (method, path)
        for path, path_item in schema["paths"].items()
        for method, operation in path_item.items()
        if method in {"get", "head", "post", "put", "patch", "delete"}
        and (method, path) not in PUBLIC_OPERATIONS
        and operation.get("security", schema.get("security", []))
    ]
    transport = httpx.ASGITransport(app=app, client=("198.51.100.88", 18080))
    async with httpx.AsyncClient(transport=transport, base_url="http://sokrat.test") as client:
        for method, path_template in protected:
            path = _path_for_unauthenticated_probe(path_template)
            url = f"{server_prefix}{path}"
            headers = {"Origin": "http://sokrat.test"}
            query = "?q=synthetic-security-probe" if method == "get" else ""
            response = await client.request(
                method.upper(),
                f"{url}{query}",
                headers=headers,
                json={} if method in {"post", "put", "patch"} else None,
            )
            assert response.status_code in {401, 403, 404}, (
                f"Unauthenticated {method.upper()} {path_template} returned {response.status_code}"
            )
            assert response.status_code < 500


@pytest.mark.anyio
async def test_thirty_synthetic_sessions_read_their_scoped_dashboard_concurrently(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    reader = env.readers["alpha_reader"]
    clients: list[httpx.AsyncClient] = []
    async with AsyncExitStack() as stack:
        for _ in range(30):
            client = await stack.enter_async_context(authenticated_client(env, reader))
            clients.append(client)
            assert client.cookies

        results = await asyncio.gather(*(client.get("/api/v1/me/learning") for client in clients))

    assert len(results) == 30
    assert all(response.status_code == 200 for response in results)
    assert all(isinstance(response.json(), dict) for response in results)
