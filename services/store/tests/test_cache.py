from hashlib import sha256

from ideacommon.cache_keys import retrieval_key, verdict_key
from ideacommon.metrics import cache_hits_total, cache_misses_total
from ideacommon.store import CacheWrite

from services.store.src.services.cache import Cache


class MemoryCache:
    def __init__(self) -> None:
        self.entries: dict[str, tuple[str, int]] = {}

    def get(self, key: str) -> str | None:
        return self.entries[key][0] if key in self.entries else None

    def put(self, key: str, value: str, ttl: int) -> None:
        self.entries[key] = (value, ttl)


def test_cache_keys() -> None:
    key = verdict_key("idea", 1, "r1", "m11@v1", "hash")
    assert key == f"verdict:{sha256(b'idea').hexdigest()}:1:r1:m11@v1:hash"
    assert key != verdict_key("idea", 2, "r1", "m11@v1", "hash")
    assert key != verdict_key("idea", 1, "r2", "m11@v1", "hash")
    assert key != verdict_key("idea", 1, "r1", "m11@v2", "hash")
    assert key != verdict_key("idea", 1, "r1", "m11@v1", "other")
    expected = sha256(b'term{"a":1,"b":2}kb1').hexdigest()
    assert retrieval_key("term", {"b": 2, "a": 1}, "kb1") == expected
    assert retrieval_key("term", {"a": 1, "b": 2}, "kb2") != expected


def test_cache_visibility_metrics_and_ttl() -> None:
    repository = MemoryCache()
    cache = Cache(repository, 86400, 3600)
    missed = cache_misses_total._value.get()
    hit = cache_hits_total._value.get()
    assert not cache.get("verdict", "verdict:test").cache_hit
    cache.put("verdict", "verdict:test", CacheWrite(value=None))
    assert repository.entries["verdict:test"] == ("null", 86400)
    assert cache.get("verdict", "verdict:test").cache_hit
    assert cache_misses_total._value.get() == missed + 1
    assert cache_hits_total._value.get() == hit + 1
    cache.put("retrieval", "test", CacheWrite(value=["card"]))
    assert repository.entries["retrieval:test"][1] == 3600
    assert cache.get("retrieval", "test").value == ["card"]
    cache.put("retrieval", "test", CacheWrite(value=[], ttl=1))
    assert repository.entries["retrieval:test"][1] == 1
