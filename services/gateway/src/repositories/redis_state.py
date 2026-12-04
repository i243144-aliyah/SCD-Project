"""Redis operations shared by the sliding windows, run slots and SSE."""

from typing import cast
from uuid import UUID

from redis.asyncio import Redis

WINDOW = """
local timestamp = redis.call('TIME')
local now = timestamp[1] * 1000 + math.floor(timestamp[2] / 1000)
local window = 60000
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then
    local first = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    return math.max(1, math.ceil((tonumber(first[2]) + window - now) / 1000))
end
redis.call('ZADD', KEYS[1], now, ARGV[2])
redis.call('PEXPIRE', KEYS[1], window)
return 0
"""
RESERVE = """
if redis.call('SCARD', KEYS[1]) >= 5 then return 0 end
return redis.call('SADD', KEYS[1], ARGV[1])
"""


def slots_key(user_id: UUID) -> str:
    return f"gateway:active:{user_id}"


class RedisState:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def rate(self, key: str, limit: int, request_id: UUID) -> int:
        return cast(int, await self.redis.eval(WINDOW, 1, f"gateway:rate:{key}", limit, str(request_id)))

    async def reserve(self, user_id: UUID, run_id: UUID) -> bool:
        return bool(await self.redis.eval(RESERVE, 1, slots_key(user_id), str(run_id)))

    async def active(self, user_id: UUID) -> set[str]:
        return cast(set[str], await self.redis.smembers(slots_key(user_id)))

    async def release(self, user_id: UUID, *run_ids: str) -> None:
        if run_ids:
            await self.redis.srem(slots_key(user_id), *run_ids)

    async def last(self, run_id: UUID) -> tuple[str, dict[str, str]] | None:
        entries = cast(list[tuple[str, dict[str, str]]], await self.redis.xrevrange(
            f"run:{run_id}:events", count=1,
        ))
        return entries[0] if entries else None

    async def read(self, run_id: UUID, cursor: str) -> list[tuple[str, dict[str, str]]]:
        streams = cast(list[tuple[str, list[tuple[str, dict[str, str]]]]], await self.redis.xread(
            {f"run:{run_id}:events": cursor}, count=100, block=15000,
        ))
        return [entry for _, entries in streams for entry in entries]
