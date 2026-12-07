"""Integration tests for Milestone 1 health endpoints and error handling."""

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app


@pytest.mark.integration
async def test_health_endpoints_return_ok_when_db_connected() -> None:
    app = create_app()
    with (
        patch("app.main.check_database_health", new=AsyncMock(return_value=True)),
        patch("app.api.router.check_database_health", new=AsyncMock(return_value=True)),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            root_resp = await client.get("/health")
            v1_resp = await client.get("/api/v1/health")

    assert root_resp.status_code == 200
    assert root_resp.json()["status"] == "ok"
    assert root_resp.json()["database"] == "connected"
    assert "X-Request-Id" in root_resp.headers

    assert v1_resp.status_code == 200
    assert v1_resp.json()["status"] == "ok"


@pytest.mark.integration
async def test_health_endpoint_reports_degraded_when_db_unavailable() -> None:
    app = create_app()
    with patch("app.api.router.check_database_health", new=AsyncMock(return_value=False)):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/v1/health")

    assert resp.status_code == 200
    assert resp.json()["status"] == "degraded"
    assert resp.json()["database"] == "unavailable"


@pytest.mark.integration
async def test_404_uses_standard_error_envelope() -> None:
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/api/v1/does-not-exist")

    assert resp.status_code == 404
    body = resp.json()
    assert "error" in body
    assert body["error"]["code"] == "HTTP_404"
