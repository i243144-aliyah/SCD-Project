from uuid import uuid4

import httpx
import pytest
from ideacommon import replay
from ideacommon.config import Settings

from services.agentops.src import main as agentops_main
from services.agentops.src.main import create_app


@pytest.mark.asyncio
async def test_trace_batch_validates_and_logs(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = str(uuid4())
    caplog.set_level("INFO")
    monkeypatch.setattr(
        agentops_main, "load_settings",
        lambda: Settings(_env_file=None),  # type: ignore[call-arg]
    )
    monkeypatch.setattr(replay, "append_trace", lambda run_id, record: None)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(create_app()), base_url="http://agentops.test",
    ) as client:
        response = await client.post("/trace", json=[
            {"run_id": run_id, "step_id": 1, "agent": "gateway", "kind": "tool_call"},
        ])
        invalid = await client.post("/trace", json=[{"run_id": run_id}])

    assert response.status_code == 204
    assert invalid.status_code == 422
    assert "Received trace from gateway" in caplog.text
