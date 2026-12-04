"""Portable, versioned JSONL snapshots without vector payloads."""

import json
from collections.abc import Iterable, Iterator
from itertools import batched
from typing import Any

from psycopg import Connection, sql
from psycopg.types.json import Jsonb

from .embeddings import Embed, vector_literal
from .normalise import canonical_url, card_id, content_hash

TABLES = {
    "cards": [
        "id",
        "name",
        "one_liner",
        "problem",
        "customer",
        "niche",
        "niche_tags",
        "stage",
        "funding_usd",
        "source",
        "url",
        "canonical_url",
        "published_at",
        "fetched_at",
        "text",
        "kind",
    ],
    "card_sources": ["card_id", "platform", "url", "fetched_at", "external_id"],
    "chunks": ["chunk_id", "card_id", "ord", "text", "kind", "date", "content_hash"],
}


def export_rows(conn: Connection[Any]) -> Iterator[str]:
    yield json.dumps({"version": 1})
    for table, columns in TABLES.items():
        with conn.cursor(f"snapshot_{table}") as cursor:
            query = sql.SQL("SELECT row_to_json(t)::text FROM (SELECT {} FROM kb.{} ORDER BY {}) t")
            cursor.execute(
                query.format(
                    sql.SQL(", ").join(map(sql.Identifier, columns)),
                    sql.Identifier(table),
                    sql.SQL(", ").join(
                        map(sql.Identifier, columns[:3] if table == "card_sources" else columns[:1])
                    ),
                )
            )
            for (payload,) in cursor:
                yield f'{{"table":"{table}","row":{payload}}}'


def restore_rows(conn: Connection[Any], lines: Iterable[str], embed: Embed) -> dict[str, int]:
    records = iter(lines)
    if json.loads(next(records, "null")) != {"version": 1}:
        raise ValueError("Unsupported snapshot version")
    counts = dict.fromkeys(TABLES, 0)
    conn.execute("SELECT pg_advisory_xact_lock(4432, 7)")
    for batch in batched(records, 32):
        pending = []
        for line in batch:
            entry = json.loads(line)
            table, row = entry["table"], entry["row"]
            fields = TABLES[table]
            if row.keys() != set(fields):
                raise ValueError(f"Invalid snapshot fields for {table}")
            if table == "cards":
                url = canonical_url(row["url"])
                if row["canonical_url"] != url or row["id"] != card_id(url):
                    raise ValueError("Invalid card identity")
                existing = conn.execute(
                    "SELECT canonical_url, name, text, kind FROM kb.cards WHERE id=%s",
                    (row["id"],),
                ).fetchone()
                if existing is not None and existing != tuple(
                    row[key] for key in ("canonical_url", "name", "text", "kind")
                ):
                    raise ValueError("Snapshot conflicts with an existing card")
                if row["niche"] is not None:
                    conn.execute(
                        "INSERT INTO kb.niches (id, name) VALUES (%s,%s) ON CONFLICT (id) DO NOTHING",
                        (row["niche"], row["niche"]),
                    )
            if table == "chunks":
                if row["chunk_id"] != f"{row['card_id']}#c{row['ord']}" or row[
                    "content_hash"
                ] != content_hash(row["text"]):
                    raise ValueError("Invalid chunk identity or hash")
                existing_chunk = conn.execute(
                    "SELECT content_hash FROM kb.chunks WHERE chunk_id=%s",
                    (row["chunk_id"],),
                ).fetchone()
                if existing_chunk is None:
                    pending.append(row)
                elif existing_chunk[0] != row["content_hash"]:
                    raise ValueError("Snapshot conflicts with an existing chunk")
                continue
            query = sql.SQL(
                "INSERT INTO kb.{table} ({fields}) SELECT {fields} "
                "FROM jsonb_populate_record(NULL::kb.{table}, %s) ON CONFLICT DO NOTHING"
            ).format(
                fields=sql.SQL(", ").join(map(sql.Identifier, fields)),
                table=sql.Identifier(table),
            )
            counts[table] += conn.execute(query, (Jsonb(row),)).rowcount
        for row, vector in zip(
            pending, embed([row["text"] for row in pending]) if pending else [], strict=True
        ):
            counts["chunks"] += conn.execute(
                """INSERT INTO kb.chunks (chunk_id,card_id,ord,text,kind,date,content_hash,embedding)
                SELECT chunk_id,card_id,ord,text,kind,date,content_hash,%s::vector
                FROM jsonb_populate_record(NULL::kb.chunks,%s)""",
                (vector_literal(vector), Jsonb(row)),
            ).rowcount
    return counts
