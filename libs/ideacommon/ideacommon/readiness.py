"""Optional dependency checks for service readiness probes."""

from pydantic import SecretStr

_TIMEOUT_SECONDS = 2


def postgres_ready(url: SecretStr | None) -> bool:
    if url is None:
        return False

    import psycopg

    dsn = url.get_secret_value()
    if dsn.startswith("postgresql+psycopg://"):
        dsn = "postgresql://" + dsn.removeprefix("postgresql+psycopg://")
    with psycopg.connect(dsn, connect_timeout=_TIMEOUT_SECONDS):
        return True


def redis_ready(url: SecretStr | None) -> bool:
    if url is None:
        return False

    from redis import Redis

    with Redis.from_url(
        url.get_secret_value(),
        socket_connect_timeout=_TIMEOUT_SECONDS,
        socket_timeout=_TIMEOUT_SECONDS,
    ) as client:
        return client.ping() is True
