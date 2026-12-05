"""Verify the shared endpoints of the analyst service."""

from importlib import import_module

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_health_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_SHA", "test-sha")
    monkeypatch.setattr("ideacommon.readiness.postgres_ready", lambda _url: True)
    app = import_module("services.analyst.src.main").create_app()
    transport = ASGITransport(app)
    async with AsyncClient(transport=transport, base_url="http://service.test") as client:
        assert (await client.get("/health")).json() == {"status": "ok"}
        assert (await client.get("/ready")).json() == {"status": "ready"}
        assert (await client.get("/meta")).json() == {
            "service": "analyst", "module_id": "M7", "version": "test-sha",
        }
        metrics = await client.get("/metrics")
        assert metrics.status_code == 200
        assert "http_requests_total" in metrics.text
