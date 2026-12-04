"""Deduplicate and write one source at a time in a transaction."""

import json
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from difflib import SequenceMatcher
from itertools import batched, groupby
from math import sqrt
from pathlib import Path
from typing import Any
from uuid import uuid4

from ideacommon.scouts import RawItem
from psycopg import Connection
from psycopg.types.json import Jsonb

from .embeddings import Embed, vector_literal
from .normalise import (
    canonical_url,
    card_id,
    chunk_words,
    classify,
    clean,
    content_hash,
    extract_fields,
)
from .raw import captures


@dataclass
class Stats:
    added: int = 0
    embedded: int = 0
    drops: Counter[str] = field(default_factory=Counter)


@dataclass
class Card:
    raw: RawItem
    fetched_at: datetime
    canonical: str
    id: str
    title: str
    text: str
    chunks: list[str]
    existing: bool
    hashes: dict[int, str]
    vectors: dict[int, list[float]] = field(default_factory=dict)


def title_key(title: str) -> str:
    return " ".join("".join(char if char.isalnum() else " " for char in title.casefold()).split())


def near_duplicate(
    title: str,
    vector: list[float],
    candidates: Iterable[tuple[str, list[float]]],
) -> bool:
    name = title_key(title)
    for candidate, embedding in candidates:
        similarity = SequenceMatcher(None, name, candidate, autojunk=False)
        if similarity.real_quick_ratio() < 0.9 or similarity.quick_ratio() < 0.9:
            continue
        if similarity.ratio() < 0.9:
            continue
        norm = sqrt(sum(value * value for value in vector))
        other_norm = sqrt(sum(value * value for value in embedding))
        if other_norm and sum(a * b for a, b in zip(vector, embedding, strict=True)) > (
            0.95 * norm * other_norm
        ):
            return True
    return False


def provenance(conn: Connection[Any], card: str, raw: RawItem, fetched_at: datetime) -> None:
    conn.execute(
        """INSERT INTO kb.card_sources (card_id, platform, url, fetched_at, external_id)
        VALUES (%s, %s, %s, %s, %s) ON CONFLICT (platform, external_id) DO NOTHING""",
        (card, raw.source, str(raw.url), fetched_at, raw.external_id),
    )


def prepare(
    conn: Connection[Any],
    raw: RawItem,
    fetched_at: datetime,
    stats: Stats,
) -> Card | None:
    try:
        canonical = canonical_url(str(raw.url))
    except ValueError:
        stats.drops["invalid_url"] += 1
        return None
    key = card_id(canonical)
    title = clean(raw.title)
    if not title:
        stats.drops["empty_title"] += 1
        return None
    text = clean(raw.text)
    previous = conn.execute(
        "SELECT card_id FROM kb.card_sources WHERE platform=%s AND external_id=%s",
        (raw.source, raw.external_id),
    ).fetchone()
    if previous and previous[0] != key:
        stats.drops["known_alternate"] += 1
        return None
    known = conn.execute(
        """SELECT c.canonical_url, c.fetched_at, c.text, c.name, c.source, c.kind,
            EXISTS (SELECT 1 FROM kb.card_sources s WHERE s.card_id=c.id
                AND s.platform=%s AND s.external_id=%s)
        FROM kb.cards c WHERE c.id=%s""",
        (raw.source, raw.external_id, key),
    ).fetchone()
    if known:
        if known[0] != canonical:
            stats.drops["id_collision"] += 1
            return None
        if (
            not known[6]
            or known[4] != raw.source
            or known[1] > fetched_at
            or (known[2], known[3], known[5]) == (text, title, raw.kind)
        ):
            provenance(conn, key, raw, fetched_at)
            stats.drops["same_url"] += 1
            return None
    hashes = (
        dict(
            conn.execute(
                "SELECT ord, content_hash FROM kb.chunks WHERE card_id=%s",
                (key,),
            ).fetchall()
        )
        if known
        else {}
    )
    return Card(
        raw,
        fetched_at,
        canonical,
        key,
        title,
        text,
        list(chunk_words(text or title)),
        bool(known),
        hashes,
    )


def write_card(conn: Connection[Any], card: Card) -> None:
    raw = card.raw
    one_liner, problem, customer = extract_fields(card.text, card.title)
    conn.execute(
        """INSERT INTO kb.cards (id, name, one_liner, problem, customer, source, url,
            canonical_url, published_at, fetched_at, text, kind)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, one_liner=EXCLUDED.one_liner,
            problem=EXCLUDED.problem, customer=EXCLUDED.customer, text=EXCLUDED.text,
            kind=EXCLUDED.kind, published_at=EXCLUDED.published_at,
            fetched_at=EXCLUDED.fetched_at""",
        (
            card.id,
            card.title,
            one_liner,
            problem,
            customer,
            raw.source,
            str(raw.url),
            card.canonical,
            raw.created_at,
            card.fetched_at,
            card.text,
            raw.kind,
        ),
    )
    provenance(conn, card.id, raw, card.fetched_at)
    for ordinal, chunk in enumerate(card.chunks):
        kind = classify(chunk, raw.kind)
        if ordinal not in card.vectors:
            conn.execute(
                "UPDATE kb.chunks SET kind=%s, date=%s WHERE card_id=%s AND ord=%s",
                (kind, raw.created_at, card.id, ordinal),
            )
            continue
        conn.execute(
            """INSERT INTO kb.chunks (chunk_id, card_id, ord, text, kind, embedding, date, content_hash)
            VALUES (%s,%s,%s,%s,%s,%s::vector,%s,%s)
            ON CONFLICT (chunk_id) DO UPDATE SET text=EXCLUDED.text, kind=EXCLUDED.kind,
                embedding=EXCLUDED.embedding, date=EXCLUDED.date, content_hash=EXCLUDED.content_hash""",
            (
                f"{card.id}#c{ordinal}",
                card.id,
                ordinal,
                chunk,
                kind,
                vector_literal(card.vectors[ordinal]),
                raw.created_at,
                content_hash(chunk),
            ),
        )
    conn.execute(
        "DELETE FROM kb.chunks WHERE card_id=%s AND ord >= %s", (card.id, len(card.chunks))
    )


def ingest(conn: Connection[Any], root: Path, embed: Embed) -> dict[str, Stats]:
    if not root.is_dir():
        raise FileNotFoundError(root)
    results: dict[str, Stats] = {}
    for source, records in groupby(captures(root), key=lambda entry: entry[0]):
        started = datetime.now(UTC)
        stats = Stats()
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(4432, 7)")
            candidates = {
                key: (title_key(name), json.loads(embedding))
                for key, name, embedding in conn.execute(
                    """SELECT c.id, c.name, ch.embedding::text FROM kb.cards c
                    JOIN kb.chunks ch ON ch.card_id=c.id AND ch.ord=0 WHERE c.source=%s ORDER BY c.id""",
                    (source,),
                )
            }
            for batch in batched(records, 24):
                pending = []
                seen: set[str] = set()
                for _, fetched_at, raw in batch:
                    if raw is None:
                        stats.drops["invalid_record"] += 1
                        continue
                    card = prepare(conn, raw, fetched_at, stats)
                    if card is not None:
                        pending.append(card)
                work = [
                    (card, ordinal, chunk)
                    for card in pending
                    for ordinal, chunk in enumerate(card.chunks)
                    if card.hashes.get(ordinal) != content_hash(chunk)
                ]
                if work:
                    texts = list(dict.fromkeys(chunk for _, _, chunk in work))
                    vectors = dict(zip(texts, embed(texts), strict=True))
                    for card, ordinal, chunk in work:
                        card.vectors[ordinal] = vectors[chunk]
                    stats.embedded += len(texts)
                for card in pending:
                    if card.id in seen:
                        refreshed = prepare(conn, card.raw, card.fetched_at, stats)
                        if refreshed is None:
                            continue
                        card.existing = refreshed.existing
                    seen.add(card.id)
                    first = card.vectors.get(0)
                    alternate = (
                        next(
                            (
                                key
                                for key, candidate in candidates.items()
                                if near_duplicate(card.title, first, (candidate,))
                            ),
                            None,
                        )
                        if not card.existing and first is not None
                        else None
                    )
                    if alternate is not None:
                        provenance(conn, alternate, card.raw, card.fetched_at)
                        stats.drops["near_duplicate"] += 1
                        continue
                    write_card(conn, card)
                    stats.added += int(not card.existing)
                    if first is not None:
                        candidates[card.id] = (title_key(card.title), first)
            conn.execute(
                """INSERT INTO kb.ingestion_runs VALUES (%s,%s,%s,%s,%s,now(),%s,%s,%s)""",
                (
                    uuid4(),
                    source,
                    stats.added,
                    stats.drops.total(),
                    started,
                    "complete",
                    Jsonb(dict(stats.drops)),
                    stats.embedded,
                ),
            )
        results[source] = stats
    return results
