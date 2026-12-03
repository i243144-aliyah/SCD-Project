from typing import cast
from uuid import UUID

from ideacommon.schemas import RunEvent
from redis.asyncio import Redis


class StreamEvents:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def append(self, event: RunEvent) -> None:
        await self.redis.xadd(f"run:{event.run_id}:events", {"event": event.model_dump_json()})

    async def read(self, run_id: UUID, cursor: str) -> list[tuple[str, RunEvent]]:
        streams = await self.redis.xread(
            {f"run:{run_id}:events": cursor}, count=100, block=2000,
        )
        decoded = cast(list[tuple[str, list[tuple[str, dict[str, str]]]]], streams)
        return [
            (entry_id, RunEvent.model_validate_json(fields["event"]))
            for _, entries in decoded
            for entry_id, fields in entries
        ]
