"""Hybrid chunk search and evidence-ID lookup."""

from __future__ import annotations

from typing import Any

from ideacommon.errors import ServiceError
from psycopg import AsyncConnection, Error
from pydantic import SecretStr

from jobs.ingestion.ingestion.embeddings import vector_literal

RRF_K = 60
CANDIDATE_LIMIT = 100


def _dsn(database: SecretStr | None) -> str:
    if database is None:
        raise ServiceError(503, "kb_unavailable", "KB database is unavailable")
    return database.get_secret_value().replace("postgresql+psycopg://", "postgresql://", 1)


async def hybrid_search(
    database: SecretStr | None,
    query: str,
    embedding: list[float],
    limit: int,
) -> list[dict[str, Any]]:
    try:
        async with (
            await AsyncConnection.connect(
                _dsn(database), connect_timeout=2, options="-c statement_timeout=10000",
            ) as conn,
            conn.cursor() as cursor,
        ):
            await cursor.execute(
                """
                WITH search_terms AS (
                    SELECT websearch_to_tsquery('english', %s) AS terms
                ),
                lexical AS (
                    SELECT ch.chunk_id, row_number() OVER (
                        ORDER BY ts_rank_cd(ch.tsv, search_terms.terms) DESC, ch.chunk_id
                    ) AS rank
                    FROM kb.chunks AS ch CROSS JOIN search_terms
                    WHERE ch.tsv @@ search_terms.terms
                    ORDER BY ts_rank_cd(ch.tsv, search_terms.terms) DESC, ch.chunk_id
                    LIMIT %s
                ),
                semantic AS (
                    SELECT ch.chunk_id, row_number() OVER (
                        ORDER BY ch.embedding <=> %s::vector, ch.chunk_id
                    ) AS rank
                    FROM kb.chunks AS ch
                    ORDER BY ch.embedding <=> %s::vector, ch.chunk_id
                    LIMIT %s
                ),
                ranked AS (
                    SELECT chunk_id, rank FROM lexical
                    UNION ALL
                    SELECT chunk_id, rank FROM semantic
                ),
                fused AS (
                    SELECT chunk_id, sum(1.0 / (%s + rank)) AS score
                    FROM ranked
                    GROUP BY chunk_id
                )
                SELECT ch.chunk_id, ch.card_id, c.name, c.one_liner, ch.text,
                       c.source, c.url, 1 - (ch.embedding <=> %s::vector) AS score
                FROM fused
                JOIN kb.chunks AS ch ON ch.chunk_id = fused.chunk_id
                JOIN kb.cards AS c ON c.id = ch.card_id
                ORDER BY fused.score DESC, ch.chunk_id
                LIMIT %s
                """,
                (
                    query, CANDIDATE_LIMIT, vector_literal(embedding), vector_literal(embedding),
                    CANDIDATE_LIMIT, RRF_K, vector_literal(embedding), limit,
                ),
            )
            rows = await cursor.fetchall()
    except ServiceError:
        raise
    except (Error, ValueError):
        raise ServiceError(503, "kb_unavailable", "KB search failed") from None

    return [
        {
            "id": str(row[0]), "card_id": str(row[1]), "name": str(row[2]),
            "summary": str(row[3]), "text": str(row[4]), "source": str(row[5]),
            "url": str(row[6]), "score": float(row[7]),
        }
        for row in rows
    ]


async def nearest_cards(
    database: SecretStr | None,
    embedding: list[float],
    limit: int,
) -> list[dict[str, Any]]:
    vector = vector_literal(embedding)
    try:
        async with (
            await AsyncConnection.connect(
                _dsn(database), connect_timeout=2, options="-c statement_timeout=10000",
            ) as conn,
            conn.cursor() as cursor,
        ):
            await cursor.execute(
                """
                WITH top_chunks AS (
                    SELECT chunk_id, card_id, text,
                           embedding <=> %s::vector AS distance
                    FROM kb.chunks
                    ORDER BY embedding <=> %s::vector, chunk_id
                    LIMIT %s
                ),
                nearest AS (
                    SELECT DISTINCT ON (c.id)
                           c.id, c.name, c.one_liner, ch.text, c.source, c.url,
                           1 - ch.distance AS similarity
                    FROM top_chunks AS ch
                    JOIN kb.cards AS c ON c.id = ch.card_id
                    ORDER BY c.id, ch.distance, ch.chunk_id
                )
                SELECT id, name, one_liner, text, source, url, similarity
                FROM nearest
                ORDER BY similarity DESC, id
                LIMIT %s
                """,
                (vector, vector, CANDIDATE_LIMIT, limit),
            )
            rows = await cursor.fetchall()
    except ServiceError:
        raise
    except (Error, ValueError):
        raise ServiceError(503, "kb_unavailable", "KB neighbor search failed") from None

    return [
        {
            "id": str(row[0]), "card_id": str(row[0]), "name": str(row[1]),
            "summary": str(row[2]), "text": str(row[3]), "source": str(row[4]),
            "url": str(row[5]), "score": float(row[6]),
        }
        for row in rows
    ]


async def existing_evidence_ids(
    database: SecretStr | None,
    evidence_ids: list[str],
) -> set[str]:
    if not evidence_ids:
        return set()
    try:
        async with (
            await AsyncConnection.connect(
                _dsn(database), connect_timeout=2, options="-c statement_timeout=5000",
            ) as conn,
            conn.cursor() as cursor,
        ):
            await cursor.execute(
                "SELECT chunk_id FROM kb.chunks WHERE chunk_id = ANY(%s)",
                (list(set(evidence_ids)),),
            )
            rows = await cursor.fetchall()
    except ServiceError:
        raise
    except Error:
        raise ServiceError(503, "kb_unavailable", "KB evidence validation failed") from None
    return {str(row[0]) for row in rows}
