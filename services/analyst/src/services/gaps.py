"""Gap detection: find niche pairs with low cross-niche card overlap."""

from __future__ import annotations

import hashlib
from collections import defaultdict

import numpy as np


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def _parse_embedding(text: str) -> np.ndarray:
    text = text.strip()
    if text.startswith("["):
        return np.array([float(x) for x in text[1:-1].split(",")], dtype=np.float32)
    raise ValueError(f"Unexpected embedding format: {text[:40]}")


def detect_gaps(
    card_rows: list[dict],
    gap_threshold: float = 0.55,
    min_cards: int = 2,
) -> list[dict]:
    """Return gap records for niche pairs whose centroid similarity < gap_threshold."""
    niche_embeddings: dict[str, list[np.ndarray]] = defaultdict(list)
    for row in card_rows:
        nid = row.get("niche")
        emb_text = row.get("embedding_text", "")
        if nid and emb_text:
            try:
                niche_embeddings[nid].append(_parse_embedding(emb_text))
            except ValueError:
                continue

    # Require at least min_cards per niche
    eligible = {
        nid: vecs
        for nid, vecs in niche_embeddings.items()
        if len(vecs) >= min_cards
    }

    # Compute centroids
    centroids: dict[str, np.ndarray] = {
        nid: np.mean(vecs, axis=0) for nid, vecs in eligible.items()
    }

    niche_ids = sorted(centroids.keys())
    gaps = []
    for i, a in enumerate(niche_ids):
        for b in niche_ids[i + 1 :]:
            sim = _cosine(centroids[a], centroids[b])
            if sim < gap_threshold:
                gap_id = hashlib.sha256(f"{a}:{b}".encode()).hexdigest()[:16]
                gaps.append(
                    {"id": f"gap_{gap_id}", "niche_a": a, "niche_b": b, "similarity": sim}
                )

    return sorted(gaps, key=lambda g: g["similarity"])
