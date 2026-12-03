"""Verify the shared endpoints of the store service."""

from importlib import import_module

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_health_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_SHA", "test-sha")
    service = import_module("services.store.src.main")

    async def reachable(_: object) -> bool:
        return True

    monkeypatch.setattr(service, "postgres_ready", reachable)
    monkeypatch.setattr(service, "redis_ready", reachable)
    app = service.create_app()
    transport = ASGITransport(app)
    async with AsyncClient(transport=transport, base_url="http://service.test") as client:
        assert (await client.get("/health")).json() == {"status": "ok"}
        assert (await client.get("/ready")).json() == {"status": "ready"}
        assert (await client.get("/meta")).json() == {
            "service": "store", "module_id": "M2", "version": "test-sha",
        }
        metrics = await client.get("/metrics")
        assert metrics.status_code == 200
        assert "http_requests_total" in metrics.text


@pytest.mark.asyncio
@pytest.mark.parametrize("failing_check", ["postgres_ready", "redis_ready"])
async def test_readiness_failure(monkeypatch: pytest.MonkeyPatch, failing_check: str) -> None:
    service = import_module("services.store.src.main")

    async def reachable(_: object) -> bool:
        return True

    async def unavailable(_: object) -> bool:
        return False

    monkeypatch.setattr(service, "postgres_ready", reachable)
    monkeypatch.setattr(service, "redis_ready", reachable)
    monkeypatch.setattr(service, failing_check, unavailable)
    transport = ASGITransport(service.create_app())
    async with AsyncClient(transport=transport, base_url="http://service.test") as client:
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/ready")).status_code == 503
