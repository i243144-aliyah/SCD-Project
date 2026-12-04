import asyncio
import os
from uuid import uuid4

import pytest
from ideacommon.schemas import RunEvent
from redis.asyncio import Redis

from services.gateway.src.repositories.redis_state import RedisState, slots_key


@pytest.mark.integration
@pytest.mark.asyncio
async def test_redis_limits_and_stream_resume() -> None:
    address = os.environ.get("GATEWAY_TEST_REDIS_URL")
    if not address:
        pytest.fail("Set GATEWAY_TEST_REDIS_URL for the Gateway Redis integration test")
    async with Redis.from_url(address, decode_responses=True, protocol=2) as client:
        state = RedisState(client)
        user = uuid4()
        run = uuid4()
        rate_key = f"integration:{user}"
        stream_key = f"run:{run}:events"
        try:
            results = await asyncio.gather(*(state.rate(rate_key, 10, uuid4()) for _ in range(11)))
            assert results.count(0) == 10
            assert 1 <= max(results) <= 60
            ids = [uuid4() for _ in range(6)]
            slots = await asyncio.gather(*(state.reserve(user, item) for item in ids))
            assert slots.count(True) == 5
            await state.release(user, str(ids[slots.index(True)]))
            assert await state.reserve(user, ids[slots.index(False)])
            for name in ("run_started", "done"):
                event = RunEvent.model_validate({"run_id": str(run), "type": name})
                await client.xadd(stream_key, {"event": event.model_dump_json()})
            last = await state.last(run)
            assert last is not None and RunEvent.model_validate_json(last[1]["event"]).type == "done"
            entries = await state.read(run, "0-0")
            assert len(entries) == 2
            resumed = await state.read(run, entries[0][0])
            assert resumed == [entries[1]]
        finally:
            await client.delete(f"gateway:rate:{rate_key}", slots_key(user), stream_key)
