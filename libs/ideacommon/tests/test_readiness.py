from unittest.mock import MagicMock

import pytest
from ideacommon.readiness import postgres_ready, redis_ready
from pydantic import SecretStr


def test_postgres_check_uses_driver_dsn_and_closes_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connect = MagicMock()
    monkeypatch.setattr("psycopg.connect", connect)

    assert not postgres_ready(None)
    connect.assert_not_called()
    assert postgres_ready(SecretStr("postgresql+psycopg://user:pass@postgres:5432/idea"))
    connect.assert_called_once_with("postgresql://user:pass@postgres:5432/idea", connect_timeout=2)
    connect.return_value.__exit__.assert_called_once_with(None, None, None)


def test_redis_check_requires_pong_and_closes_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    from_url = MagicMock()
    manager = from_url.return_value
    ping = manager.__enter__.return_value.ping
    ping.side_effect = [True, False]
    monkeypatch.setattr("redis.Redis.from_url", from_url)

    assert not redis_ready(None)
    from_url.assert_not_called()
    url = SecretStr("redis://redis:6379/0")
    assert redis_ready(url)
    assert not redis_ready(url)
    from_url.assert_called_with(
        "redis://redis:6379/0", socket_timeout=2, socket_connect_timeout=2,
    )
    assert manager.__exit__.call_count == 2
