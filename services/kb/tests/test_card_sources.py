from typing import Any
from unittest.mock import AsyncMock

import pytest
from ideacommon.sources import CardSourceLookup
from pydantic import SecretStr

from services.kb.src.repositories import card_sources


@pytest.mark.asyncio
@pytest.mark.parametrize("table_exists", [False, True])
async def test_kb_membership(monkeypatch: pytest.MonkeyPatch, table_exists: bool) -> None:
    class FakeCursor:
        def __init__(self) -> None:
            self.execute = AsyncMock()
            self.fetchall = AsyncMock(side_effect=[
                [("source",), ("url",), ("external_id",)] if table_exists else [],
                [("https://example.org/a", None), ("https://example.org/old", "two")],
            ])

        async def __aenter__(self) -> Any:
            return self

        async def __aexit__(self, *_: object) -> None:
            pass

    cursor = FakeCursor()

    class FakeConnection:
        async def __aenter__(self) -> Any:
            return self

        async def __aexit__(self, *_: object) -> None:
            pass

        def cursor(self) -> FakeCursor:
            return cursor

    monkeypatch.setattr("services.kb.src.repositories.card_sources.AsyncConnection.connect", AsyncMock(return_value=FakeConnection()))
    request = CardSourceLookup.model_validate({"source": "hn", "items": [
        {"external_id": "one", "url": "https://example.org/a"},
        {"external_id": "two", "url": "https://example.org/new"},
        {"external_id": "three", "url": "https://example.org/other"},
    ]})
    result = await card_sources.known_sources(SecretStr("fake-connection"), request)
    assert result.external_ids == (["one", "two"] if table_exists else [])
