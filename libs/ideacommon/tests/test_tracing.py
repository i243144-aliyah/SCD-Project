import json

import httpx
import pytest
import respx
from ideacommon.logging import run_id_var
from ideacommon.schemas import TraceRecord
from ideacommon.tracing import TraceClient


def make_record(step: int) -> TraceRecord:
    return TraceRecord(run_id="r", step_id=step, agent="scout", kind="tool_call")


@pytest.mark.asyncio
@respx.mock
async def test_batch_delivery_and_step_error() -> None:
    route = respx.post("http://agentops.test/trace").respond(200)
    async with TraceClient("http://agentops.test", batch_size=2) as client:
        with pytest.raises(RuntimeError, match="example failure"):
            async with client.trace_step("r", "scout", "tool_call", step_id=1):
                assert run_id_var.get() == "r"
                raise RuntimeError("example failure")
        assert run_id_var.get() is None
        assert not route.called
        await client.record(make_record(2))
    records = json.loads(route.calls.last.request.content)
    assert [record["step_id"] for record in records] == [1, 2]
    assert records[0]["error"] == "RuntimeError"
    assert records[0]["latency_ms"] >= 0
    assert client.pending_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_trace_failure_recovers(caplog: pytest.LogCaptureFixture) -> None:
    route = respx.post("http://agentops.test/trace").mock(side_effect=httpx.ConnectError("failed"))
    async with TraceClient("http://agentops.test") as client:
        await client.record(make_record(1))
        await client.flush()
        assert client.pending_count == 1
        assert "Trace delivery failed" in caplog.text
        route.respond(503)
        await client.flush()
        assert client.pending_count == 1
        route.respond(200)
    assert json.loads(route.calls.last.request.content)[0]["step_id"] == 1
    assert client.pending_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_trace_buffer_drops_oldest(caplog: pytest.LogCaptureFixture) -> None:
    route = respx.post("http://agentops.test/trace").respond(503)
    async with TraceClient("http://agentops.test", batch_size=1000) as client:
        for step in range(1, 1002):
            await client.record(make_record(step))
        assert client.pending_count == 1000
        assert "Dropping oldest record" in caplog.text
        route.respond(200)
    delivered = json.loads(route.calls.last.request.content)
    assert len(delivered) == 1000
    assert delivered[0]["step_id"] == 2
    assert delivered[-1]["step_id"] == 1001
