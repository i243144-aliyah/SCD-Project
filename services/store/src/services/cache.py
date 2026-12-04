"""Cache namespace, expiration and observability rules."""

from typing import Protocol

from ideacommon.errors import ServiceError
from ideacommon.metrics import cache_hits_total, cache_misses_total
from ideacommon.store import CacheKind, CacheRead, CacheWrite
from pydantic import JsonValue, TypeAdapter
from redis.exceptions import RedisError

JSON = TypeAdapter(JsonValue)


class CacheRepository(Protocol):
    def get(self, key: str) -> str | None: ...
    def put(self, key: str, value: str, ttl: int) -> None: ...


def namespaced(kind: CacheKind, key: str) -> str:
    prefix = f"{kind}:"
    return key if key.startswith(prefix) else prefix + key


class Cache:
    def __init__(self, repository: CacheRepository, verdict_ttl: int, retrieval_ttl: int) -> None:
        self.repository = repository
        self.ttls = {"verdict": verdict_ttl, "retrieval": retrieval_ttl}

    def get(self, kind: CacheKind, key: str) -> CacheRead:
        try:
            raw = self.repository.get(namespaced(kind, key))
        except RedisError:
            cache_misses_total.inc()
            raise ServiceError(503, "cache_unavailable", "Store cache is unavailable") from None
        if raw is None:
            cache_misses_total.inc()
            return CacheRead(cache_hit=False)
        cache_hits_total.inc()
        return CacheRead(cache_hit=True, value=JSON.validate_json(raw))

    def put(self, kind: CacheKind, key: str, data: CacheWrite) -> CacheRead:
        try:
            self.repository.put(
                namespaced(kind, key), JSON.dump_json(data.value).decode(), data.ttl or self.ttls[kind],
            )
        except RedisError:
            raise ServiceError(503, "cache_unavailable", "Store cache is unavailable") from None
        return CacheRead(cache_hit=False, value=data.value)
