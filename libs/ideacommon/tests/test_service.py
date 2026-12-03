import json
import logging
from typing import Never

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from ideacommon.config import Settings, load_settings
from ideacommon.errors import ServiceError, install_error_handlers
from ideacommon.health import make_health_router
from ideacommon.logging import JSONFormatter, run_id_var
from ideacommon.metrics import install_metrics


def test_settings_and_logs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_SHA", "abc")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "34.5")
    monkeypatch.setenv("JWT_SECRET", "dummy-secret")
    settings = load_settings()
    assert (settings.git_sha, settings.llm_timeout_seconds) == ("abc", 34.5)
    assert "dummy-secret" not in repr(settings)
    token = run_id_var.set("r")
    try:
        record = logging.LogRecord("test", logging.INFO, __file__, 1, "hello %s", ("world",), None)
        payload = json.loads(JSONFormatter("gateway").format(record))
        assert (payload["service"], payload["run_id"], payload["level"]) == ("gateway", "r", "INFO")
        assert payload["message"] == "hello world"
    finally:
        run_id_var.reset(token)


@pytest.mark.asyncio
async def test_health_and_metrics() -> None:
    app = FastAPI()
    calls: list[str] = []

    def sync_check() -> bool:
        calls.append("sync")
        return True

    async def async_check() -> bool:
        calls.append("async")
        return True

    app.include_router(make_health_router(
        "store", [sync_check, async_check], settings=Settings(git_sha="abc"),
    ))
    install_metrics(app)
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as client:
        assert (await client.get("/health")).json() == {"status": "ok"}
        assert (await client.get("/ready")).json() == {"status": "ready"}
        assert (await client.get("/meta")).json() == {
            "service": "store", "module_id": "M2", "version": "abc",
        }
        metrics = await client.get("/metrics")
    assert calls == ["sync", "async"]
    assert metrics.status_code == 200
    assert 'http_requests_total{method="GET",route="/health",status="200"}' in metrics.text
    assert 'http_request_seconds_count{method="GET",route="/ready"}' in metrics.text


@pytest.mark.asyncio
async def test_readiness_failure() -> None:
    app = FastAPI()

    async def unavailable() -> Never:
        raise RuntimeError("dummy-secret")

    app.include_router(make_health_router("store", [unavailable]))
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as client:
        response = await client.get("/ready")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "not_ready"
    assert "dummy-secret" not in response.text


@pytest.mark.asyncio
async def test_error_envelopes() -> None:
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/service", response_model=None)
    async def service() -> Never:
        raise ServiceError(409, "already_exists", "Already exists", {"id": "abc"})

    @app.get("/auth", response_model=None)
    async def auth() -> Never:
        raise HTTPException(401, "Sign in", headers={"WWW-Authenticate": "Bearer"})

    @app.get("/things/{number}")
    async def thing(number: int) -> int:
        return number

    @app.get("/broken", response_model=None)
    async def broken() -> Never:
        raise RuntimeError("dummy-secret")

    transport = ASGITransport(app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/service")
        assert response.status_code == 409
        assert response.json() == {
            "error": {
                "code": "already_exists", "message": "Already exists", "details": {"id": "abc"},
            },
        }
        auth_response = await client.get("/auth")
        assert auth_response.headers["WWW-Authenticate"] == "Bearer"
        assert auth_response.json()["error"]["code"] == "unauthorized"
        assert (await client.get("/missing")).json()["error"]["code"] == "not_found"
        invalid = await client.get("/things/dummy-secret")
        assert invalid.status_code == 422 and "dummy-secret" not in invalid.text
        assert invalid.json()["error"]["code"] == "validation_error"
        failed = await client.get("/broken")
        assert failed.status_code == 500 and "dummy-secret" not in failed.text
