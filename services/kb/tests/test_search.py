"""Tests for the KB search API contract."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from ideacommon.config import Settings
from pydantic import SecretStr

from services.kb.src.routes import search as search_routes


@pytest.mark.asyncio
async def test_hybrid_search_returns_chunk_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, list[float], int]] = []

    async def fake_search(
        database: SecretStr | None,
        query: str,
        embedding: list[float],
        limit: int,
    ) -> list[dict[str, Any]]:
        assert database is not None
        calls.append((query, embedding, limit))
        return [{
            "id": "card_aabbccdd#c0",
            "card_id": "card_aabbccdd",
            "name": "Example",
            "summary": "A real stored card.",
            "text": "Retrieved chunk text.",
            "source": "hackernews",
            "url": "https://news.ycombinator.com/item?id=1",
            "score": 0.02,
        }]

    monkeypatch.setattr(search_routes, "hybrid_search", fake_search)
    app = FastAPI()
    app.include_router(search_routes.make_router(
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            database_url=SecretStr("postgresql://test"),
        ),
        encoder=lambda texts: [[0.0] * 384],
    ))
    async with AsyncClient(
        transport=ASGITransport(app), base_url="http://kb.test",
    ) as client:
        response = await client.get("/search", params={"q": "customer pain", "limit": 7})

    assert response.status_code == 200
    result = response.json()[0]
    assert result["id"] == "card_aabbccdd#c0"
    assert result["text"] == "Retrieved chunk text."
    assert calls == [("customer pain", [0.0] * 384, 7)]


@pytest.mark.asyncio
async def test_search_rejects_invalid_limit() -> None:
    app = FastAPI()
    app.include_router(search_routes.make_router(
        Settings(_env_file=None),  # type: ignore[call-arg]
        encoder=lambda texts: [[0.0] * 384],
    ))
    async with AsyncClient(
        transport=ASGITransport(app), base_url="http://kb.test",
    ) as client:
        response = await client.get("/search", params={"q": "query", "limit": 101})

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_evidence_validation_reports_missing_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_existing(
        database: SecretStr | None,
        evidence_ids: list[str],
    ) -> set[str]:
        assert database is not None
        return {"card_aabbccdd#c0"}

    monkeypatch.setattr(search_routes, "existing_evidence_ids", fake_existing)
    app = FastAPI()
    app.include_router(search_routes.make_router(
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            database_url=SecretStr("postgresql://test"),
        ),
        encoder=lambda texts: [[0.0] * 384],
    ))
    async with AsyncClient(
        transport=ASGITransport(app), base_url="http://kb.test",
    ) as client:
        response = await client.post("/evidence/validate", json={
            "ids": ["card_aabbccdd#c0", "card_ffffffff#c3"],
        })

    assert response.status_code == 200
    assert response.json() == {
        "valid_ids": ["card_aabbccdd#c0"],
        "invalid_ids": ["card_ffffffff#c3"],
    }
