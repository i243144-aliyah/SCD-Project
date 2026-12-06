"""Verify the shared endpoints of the scorer service."""

from importlib import import_module

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_health_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_SHA", "test-sha")
    app = import_module("services.scorer.src.main").create_app()
    transport = ASGITransport(app)
    async with AsyncClient(transport=transport, base_url="http://service.test") as client:
        assert (await client.get("/health")).json() == {"status": "ok"}
        assert (await client.get("/ready")).json() == {
            "status": "ready", "model_loaded": False, "finetuned": "disabled",
        }
        assert (await client.get("/meta")).json() == {
            "service": "scorer", "module_id": "M10", "version": "test-sha",
        }
        metrics = await client.get("/metrics")
        assert metrics.status_code == 200
        assert "http_requests_total" in metrics.text
