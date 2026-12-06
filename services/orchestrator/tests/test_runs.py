from typing import Any, cast
from uuid import UUID

import httpx
import pytest
import respx
from ideacommon.config import Settings
from ideacommon.schemas import RunCreate, RunEvent, VerdictRequest

from services.orchestrator.src.main import create_app
from services.orchestrator.src.services.runs import Runs
from services.verdict.src.config import load_config
from services.verdict.src.engine import evaluate as evaluate_verdict


class MemoryEvents:
    def __init__(self) -> None:
        self.entries: dict[str, list[RunEvent]] = {}

    async def append(self, event: RunEvent) -> None:
        self.entries.setdefault(event.run_id, []).append(event)

    async def read(self, run_id: UUID, cursor: str) -> list[tuple[str, RunEvent]]:
        return [
            (f"{index}-0", event)
            for index, event in enumerate(self.entries[str(run_id)], start=1)
            if index > int(cursor.split("-")[0])
        ]


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("mismatched", [False, True])
async def test_run_lifecycle_and_sse_replay(mismatched: bool) -> None:
    def evaluate(request: httpx.Request) -> httpx.Response:
        run_id = "00000000-0000-0000-0000-000000000000" if mismatched else request.headers["X-Run-ID"]
        payload = VerdictRequest.model_validate_json(request.content)
        verdict = evaluate_verdict(payload.model_copy(update={"run_id": run_id}), load_config())
        return httpx.Response(200, json=verdict.model_dump(mode="json"))

    upstream = respx.post("http://verdict.test/verdict").mock(side_effect=evaluate)
    trace = respx.post("http://agentops.test/trace").respond(204)
    settings = cast(Any, Settings)(
        _env_file=None,
        verdict_url="http://verdict.test", agentops_url="http://agentops.test",
    )
    repository = MemoryEvents()
    app = create_app()
    async with (
        httpx.AsyncClient() as downstream,
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://orchestrator.test",
        ) as client,
    ):
        app.state.runs = Runs(settings, repository, downstream)
        original = await client.post("/runs", json={
            "kind": "validate", "idea_text": "Demonstration",
            "profile": {
                "user_id": "demo", "skills": [], "hours_per_week": 10, "weeks_available": 12,
                "team_size": 2, "compute": "laptop", "goal": "portfolio", "interests": [],
            },
        })
        actual_run = original.json()["run_id"]
        state = await client.get(f"/runs/{actual_run}")
        replay = await client.get(f"/runs/{actual_run}/events", headers={"Last-Event-ID": "1-0"})

    assert original.status_code == 202
    assert original.json()["status"] == "running"
    assert UUID(actual_run).version == 4
    assert upstream.calls.last.request.headers["X-Run-ID"] == actual_run
    assert actual_run.encode() in trace.calls.last.request.content
    assert "event: run_started" not in replay.text
    event_types = [event.type for event in repository.entries[actual_run]]
    if mismatched:
        assert state.json()["status"] == "error"
        assert event_types == ["run_started", "error"]
        assert "event: error" in replay.text
    else:
        assert state.json()["verdict"]["verdict"] == "GO"
        assert state.json()["status"] == "done"
        assert event_types == ["run_started", "verdict", "done"]
        assert "event: done" in replay.text


@pytest.mark.asyncio
@respx.mock
async def test_failed_validation_is_not_reported_as_done() -> None:
    respx.post("http://validators.test/features").respond(200, json={})
    respx.post("http://validators.test/scorers/all/run").respond(503)
    settings = cast(Any, Settings)(
        _env_file=None,
        validators_url="http://validators.test",
        verdict_url="http://verdict.test",
    )
    repository = MemoryEvents()
    runs = Runs(settings, repository, httpx.AsyncClient())
    request = RunCreate.model_validate({
        "kind": "validate",
        "idea_text": "Test idea",
        "profile": {
            "user_id": "demo", "skills": [], "hours_per_week": 10, "weeks_available": 12,
            "team_size": 2, "compute": "laptop", "goal": "portfolio", "interests": [],
        },
    })
    state = await runs.start(request)

    await runs.evaluate(state.run_id, request)

    assert runs.get(state.run_id).status == "error"
    assert [event.type for event in repository.entries[str(state.run_id)]] == [
        "run_started", "error",
    ]
