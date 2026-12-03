from uuid import uuid4

import httpx
import pytest
import respx

from services.gateway.src.main import create_app

PROFILE = {
    "user_id": "demo", "skills": [], "hours_per_week": 10, "weeks_available": 12,
    "team_size": 2, "compute": "laptop", "goal": "portfolio", "interests": [],
}


@pytest.mark.asyncio
@respx.mock
async def test_start_and_forward_sse(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ORCHESTRATOR_URL", "http://orchestrator.test")
    monkeypatch.setenv("AGENTOPS_URL", "http://agentops.test")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://frontend.test")
    run_id = str(uuid4())
    state = {"run_id": run_id, "status": "running"}
    upstream = respx.post("http://orchestrator.test/runs").respond(202, json=state)
    trace = respx.post("http://agentops.test/trace").respond(204)
    respx.get(f"http://orchestrator.test/runs/{run_id}").respond(200, json=state)
    stream = respx.get(f"http://orchestrator.test/runs/{run_id}/events").respond(
        200, headers={"Content-Type": "text/event-stream"}, text="id: 1-0\nevent: done\n\n",
    )
    app = create_app()
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://gateway.test")
        as client,
    ):
        result = await client.post(
            "/validate", json={"idea_text": "Demonstration", "profile": PROFILE},
            headers={"Origin": "https://frontend.test"},
        )
        status = await client.get(f"/runs/{run_id}")
        events = await client.get(f"/runs/{run_id}/events", headers={"Last-Event-ID": "0-0"})
        invalid = await client.post("/validate", json={"idea_text": "a" * 5001, "profile": PROFILE})

    assert result.status_code == 202
    assert result.headers["X-Run-ID"] == run_id
    assert result.headers["Access-Control-Allow-Origin"] == "https://frontend.test"
    assert b'"kind":"validate"' in upstream.calls.last.request.content
    assert run_id.encode() in trace.calls.last.request.content
    assert status.json()["run_id"] == run_id
    assert events.text == "id: 1-0\nevent: done\n\n"
    assert events.headers["X-Accel-Buffering"] == "no"
    assert stream.calls.last.request.headers["Last-Event-ID"] == "0-0"
    assert stream.calls.last.request.headers["X-Run-ID"] == run_id
    assert invalid.status_code == 422
    assert upstream.call_count == 1
