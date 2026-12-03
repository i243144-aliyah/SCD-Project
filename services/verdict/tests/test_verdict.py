from uuid import uuid4

import httpx
import pytest
import respx
from ideacommon.schemas import Verdict, VerdictLabel

from services.verdict.src.main import create_app


@pytest.mark.asyncio
@respx.mock
async def test_worked_example_and_trace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENTOPS_URL", "http://agentops.test")
    route = respx.post("http://agentops.test/trace").respond(204)
    run_id = str(uuid4())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(create_app()), base_url="http://verdict.test",
    ) as client:
        response = await client.post("/verdict", json={"run_id": run_id})

    assert response.status_code == 200
    verdict = Verdict.model_validate_json(response.content)
    assert (verdict.run_id, verdict.verdict, verdict.score) == (run_id, VerdictLabel.GO, 70.5)
    assert [score.score for score in verdict.scores] == [3.5, 2, 3, 4, 3.5, 4.5]
    assert run_id.encode() in route.calls.last.request.content
