"""Verify the shared endpoints of the tool-layer service."""

from importlib import import_module

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_health_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("services.tool-layer.src.main.redis_ready", lambda _: True)
    monkeypatch.setenv("GIT_SHA", "test-sha")
    app = import_module("services.tool-layer.src.main").create_app()
    transport = ASGITransport(app)
    async with AsyncClient(transport=transport, base_url="http://service.test") as client:
        assert (await client.get("/health")).json() == {"status": "ok"}
        assert (await client.get("/ready")).json() == {"status": "ready"}
        assert (await client.get("/meta")).json() == {
            "service": "tool-layer", "module_id": "M5", "version": "test-sha",
        }
        metrics = await client.get("/metrics")
        assert metrics.status_code == 200
        assert "http_requests_total" in metrics.text


@pytest.mark.asyncio
async def test_startup_requires_user_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTP_USER_AGENT", "  ")
    app = import_module("services.tool-layer.src.main").create_app()
    with pytest.raises(RuntimeError, match="HTTP_USER_AGENT"):
        async with app.router.lifespan_context(app):
            pytest.fail("The application started without a User-Agent")
