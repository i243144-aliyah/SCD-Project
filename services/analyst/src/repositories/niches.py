"""Database repository for niches in the analyst service."""

from __future__ import annotations

import json
from typing import Any

from psycopg import AsyncConnection


async def _connect(database_url: str) -> AsyncConnection:
    dsn = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    return await AsyncConnection.connect(dsn, options="-c statement_timeout=10000")


async def list_niches(database_url: str) -> list[dict[str, Any]]:
    async with await _connect(database_url) as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT id, name, size, trend_slope, trend_label, top_terms "
            "FROM kb.niches ORDER BY size DESC"
        )
        rows = await cur.fetchall()
    return [
        {
            "id": r[0], "name": r[1], "size": r[2],
            "trend_slope": r[3], "trend_label": r[4],
            "top_terms": r[5] if r[5] is not None else [],
        }
        for r in rows
    ]


async def get_niche(database_url: str, niche_id: str) -> dict[str, Any] | None:
    async with await _connect(database_url) as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT id, name, size, trend_slope, trend_label, top_terms "
            "FROM kb.niches WHERE id = %s",
            (niche_id,),
        )
        r = await cur.fetchone()
    if r is None:
        return None
    return {
        "id": r[0], "name": r[1], "size": r[2],
        "trend_slope": r[3], "trend_label": r[4],
        "top_terms": r[5] if r[5] is not None else [],
    }


async def list_gaps(database_url: str) -> list[dict[str, Any]]:
    async with await _connect(database_url) as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT id, niche_a, niche_b, similarity, detected_at "
            "FROM kb.niche_gaps ORDER BY similarity ASC"
        )
        rows = await cur.fetchall()
    return [
        {"id": r[0], "niche_a": r[1], "niche_b": r[2],
         "similarity": r[3], "detected_at": r[4]}
        for r in rows
    ]


async def upsert_niche_labels(
    database_url: str,
    updates: list[dict[str, Any]],
) -> int:
    """Update trend_label and top_terms on niches. Returns count updated."""
    if not updates:
        return 0
    async with await _connect(database_url) as conn, conn.cursor() as cur:
        count = 0
        for u in updates:
            await cur.execute(
                "UPDATE kb.niches SET trend_label = %s, top_terms = %s::jsonb WHERE id = %s",
                (u["trend_label"], json.dumps(u["top_terms"]), u["id"]),
            )
            count += cur.rowcount
        await conn.commit()
    return count


async def upsert_gaps(database_url: str, gaps: list[dict[str, Any]]) -> int:
    """Insert or replace niche gap records. Returns count inserted."""
    if not gaps:
        return 0
    async with await _connect(database_url) as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM kb.niche_gaps")
        count = 0
        for g in gaps:
            await cur.execute(
                """INSERT INTO kb.niche_gaps (id, niche_a, niche_b, similarity)
                   VALUES (%s, %s, %s, %s)
                   ON CONFLICT (niche_a, niche_b) DO UPDATE
                     SET similarity = EXCLUDED.similarity, detected_at = now()""",
                (g["id"], g["niche_a"], g["niche_b"], g["similarity"]),
            )
            count += cur.rowcount
        await conn.commit()
    return count


async def get_niche_stats(database_url: str) -> list[dict[str, Any]]:
    """Return (niche_id, month, launches) rows for trend computation."""
    async with await _connect(database_url) as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT niche_id, month, launches FROM kb.niche_stats ORDER BY niche_id, month"
        )
        rows = await cur.fetchall()
    return [{"niche_id": r[0], "month": r[1], "launches": r[2]} for r in rows]


async def get_card_embeddings(database_url: str) -> list[dict[str, Any]]:
    """Return (card_id, niche, embedding) for clustering."""
    async with await _connect(database_url) as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT ch.card_id, c.niche, ch.embedding::text "
            "FROM kb.chunks ch JOIN kb.cards c ON c.id = ch.card_id "
            "WHERE ch.ord = 0 AND c.niche IS NOT NULL"
        )
        rows = await cur.fetchall()
    return [{"card_id": r[0], "niche": r[1], "embedding_text": r[2]} for r in rows]
