"""Atomic, shared rate and page controls for Tool Layer instances."""

from typing import cast

from redis.asyncio import Redis

PAGES = """
local used = tonumber(redis.call('GET', KEYS[1]) or '0')
if used >= tonumber(ARGV[1]) then return -1 end
local next = redis.call('INCR', KEYS[1])
redis.call('EXPIRE', KEYS[1], 86400)
return next
"""
BUCKET = """
local t = redis.call('TIME')
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local per_ms = tonumber(ARGV[1]) / 60000
local capacity = tonumber(ARGV[2])
local state = redis.call('HMGET', KEYS[1], 'tokens', 'updated')
local updated = math.max(tonumber(state[2]) or now, now)
local previous = tonumber(state[2]) or updated
local tokens = math.min(capacity, (tonumber(state[1]) or capacity) + (updated - previous) * per_ms)
local delay = 0
if tokens >= 1 then
    tokens = tokens - 1
else
    delay = math.ceil((1 - tokens) / per_ms)
end
redis.call('HSET', KEYS[1], 'tokens', tostring(tokens), 'updated', tostring(updated))
redis.call('PEXPIRE', KEYS[1], math.ceil((capacity / per_ms) + 60000))
return delay
"""


class RedisState:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def reserve_page(self, run_id: str, limit: int) -> bool:
        count = cast(int, await self.redis.eval(PAGES, 1, f"tools:pages:{run_id}", limit))
        return count > 0

    async def rate_delay(self, host: str, rate: int, burst: int) -> float:
        delay = cast(int, await self.redis.eval(BUCKET, 1, f"tools:rate:{host}", rate, burst))
        return delay / 1000

    async def get(self, key: str) -> str | None:
        value = await self.redis.get(f"tools:cache:{key}")
        return str(value) if value is not None else None

    async def put(self, key: str, value: str, ttl: int) -> None:
        await self.redis.set(f"tools:cache:{key}", value, ex=ttl)
