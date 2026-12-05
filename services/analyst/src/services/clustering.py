"""K-means clustering for niches using card embeddings."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any


def _parse_embedding(text: str) -> list[float]:
    """Parse a Postgres vector literal like '[0.1,0.2,...]' into a float list."""
    text = text.strip()
    if text.startswith("["):
        return [float(x) for x in text[1:-1].split(",")]
    raise ValueError(f"Unexpected embedding format: {text[:40]}")


def extract_top_terms(card_texts: list[str], n: int = 5) -> list[str]:
    """Simple TF-IDF-free top-n term extraction via word frequency."""
    stop = {
        "the", "a", "an", "and", "or", "in", "of", "to", "for", "with",
        "is", "it", "that", "this", "on", "at", "by", "from", "are", "was",
        "be", "as", "we", "i", "you", "our", "your", "their", "not", "can",
        "how", "what", "when", "who", "has", "have", "had",
    }
    counts: Counter[str] = Counter()
    for text in card_texts:
        for word in re.findall(r"[a-z]{3,}", text.lower()):
            if word not in stop:
                counts[word] += 1
    return [w for w, _ in counts.most_common(n)]


def cluster_niches(
    card_rows: list[dict[str, Any]],
    k: int,
    random_seed: int = 42,
    min_cluster_size: int = 3,
) -> dict[str, int]:
    """Run k-means over card embeddings; return mapping card_id -> cluster_id."""
    import numpy as np  # type: ignore[import-not-found]

    if not card_rows:
        return {}

    try:
        from sklearn.cluster import KMeans  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("scikit-learn is required for clustering") from exc

    card_ids = [r["card_id"] for r in card_rows]
    embeddings = np.array(
        [_parse_embedding(r["embedding_text"]) for r in card_rows],
        dtype=np.float32,
    )

    actual_k = min(k, len(card_ids))
    km = KMeans(n_clusters=actual_k, random_state=random_seed, n_init=10)
    labels = km.fit_predict(embeddings)

    return {card_id: int(label) for card_id, label in zip(card_ids, labels)}


def assign_cluster_to_niches(
    card_rows: list[dict[str, Any]],
    card_cluster: dict[str, int],
) -> dict[str, int]:
    """Map niche_id -> majority cluster label among its cards."""
    niche_votes: dict[str, Counter[int]] = defaultdict(Counter)
    for row in card_rows:
        cid = row["card_id"]
        nid = row["niche"]
        if cid in card_cluster and nid:
            niche_votes[nid][card_cluster[cid]] += 1
    return {nid: votes.most_common(1)[0][0] for nid, votes in niche_votes.items()}
