"""Redis adapter for the Store cache."""

from redis import Redis


class RedisCache:
    def __init__(self, client: Redis | None) -> None:
        self.client = client

    def get(self, key: str) -> str | None:
        if self.client is None:
            from redis.exceptions import ConnectionError

            raise ConnectionError("Redis is unavailable")
        value = self.client.get(key)
        return value if isinstance(value, str) else None

    def put(self, key: str, value: str, ttl: int) -> None:
        if self.client is None:
            from redis.exceptions import ConnectionError

            raise ConnectionError("Redis is unavailable")
        self.client.set(key, value, ex=ttl)
