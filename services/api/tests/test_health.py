import httpx
import pytest

from sokrat.main import app


@pytest.mark.asyncio
async def test_health_is_minimal_and_does_not_expose_configuration() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://sokrat.test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "database" not in response.text
    assert "provider" not in response.text


@pytest.mark.asyncio
async def test_runtime_openapi_serves_the_complete_versioned_contract() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://sokrat.test") as client:
        response = await client.get("/api/v1/openapi.json")

    assert response.status_code == 200
    assert response.json()["paths"]["/health"]["get"]["operationId"] == "health"
    assert len(response.json()["paths"]) == 57
