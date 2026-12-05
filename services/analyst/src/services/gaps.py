"""Gap detection: find niche pairs with low cross-niche card overlap."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import Any


def _cosine(a: Any, b: Any) -> float:
    import numpy as np  # type: ignore[import-not-found]

    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def _parse_embedding(text: str) -> Any:
    import numpy as np  # type: ignore[import-not-found]

    text = text.strip()
    if text.startswith("["):
        return np.array([float(x) for x in text[1:-1].split(",")], dtype=np.float32)
    raise ValueError(f"Unexpected embedding format: {text[:40]}")


def detect_gaps(
    card_rows: list[dict[str, Any]],
    gap_threshold: float = 0.55,
    min_cards: int = 2,
) -> list[dict[str, Any]]:
    """Return gap records for niche pairs whose centroid similarity < gap_threshold."""
    import numpy as np  # type: ignore[import-not-found]

    niche_embeddings: dict[str, list[Any]] = defaultdict(list)
    for row in card_rows:
        nid = row.get("niche")
        emb_text = row.get("embedding_text", "")
        if nid and emb_text:
            try:
                niche_embeddings[nid].append(_parse_embedding(emb_text))
            except ValueError:
                continue

    eligible = {
        nid: vecs
        for nid, vecs in niche_embeddings.items()
        if len(vecs) >= min_cards
    }

    centroids: dict[str, Any] = {
        nid: np.mean(vecs, axis=0) for nid, vecs in eligible.items()
    }

    niche_ids = sorted(centroids.keys())
    gaps: list[dict[str, Any]] = []
    for i, a in enumerate(niche_ids):
        for b in niche_ids[i + 1 :]:
            sim = _cosine(centroids[a], centroids[b])
            if sim < gap_threshold:
                gap_id = hashlib.sha256(f"{a}:{b}".encode()).hexdigest()[:16]
                gaps.append(
                    {"id": f"gap_{gap_id}", "niche_a": a, "niche_b": b, "similarity": sim}
                )

    return sorted(gaps, key=lambda g: g["similarity"])
