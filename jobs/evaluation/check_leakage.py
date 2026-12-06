"""Leakage guard — verify that training data does not overlap with evaluation set (P26).

Usage:
    python -m jobs.evaluation.check_leakage
"""

from __future__ import annotations

import hashlib
import json
import sys
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
CANDIDATES_PATH = REPO_ROOT / "eval" / "labelled" / "candidates.jsonl"
FINGERPRINTS_PATH = REPO_ROOT / "eval" / "labelled" / "fingerprints.json"
DRAFTS_PATH = REPO_ROOT / "data" / "finetune" / "drafts.jsonl"


def normalize_title(title: str) -> str:
    return title.lower().strip()


def title_hash(title: str) -> str:
    return hashlib.sha256(normalize_title(title).encode()).hexdigest()


def title_similarity(title: str, candidates: set[str] | list[str]) -> float:
    normalized = normalize_title(title)
    return max(
        (SequenceMatcher(None, normalized, candidate, autojunk=False).ratio()
         for candidate in candidates),
        default=0.0,
    )


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    items = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def generate_fingerprints(candidates: list[dict[str, Any]]) -> list[dict[str, str]]:
    fingerprints = []
    for c in candidates:
        fingerprints.append({
            "id": c["id"],
            "title_hash": title_hash(c["title"]),
            "title_normalized": normalize_title(c["title"]),
        })
    return fingerprints


def save_fingerprints(fingerprints: list[dict[str, str]]) -> None:
    FINGERPRINTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with FINGERPRINTS_PATH.open("w") as f:
        json.dump(fingerprints, f, indent=2)


def check_leakage(
    fingerprints: list[dict[str, str]],
    training_items: list[dict[str, Any]],
    similarity_threshold: float = 0.9,
) -> list[dict[str, str]]:
    eval_hashes = {fp["title_hash"] for fp in fingerprints}
    eval_titles = {fp["title_normalized"] for fp in fingerprints}
    leaks = []

    for item in training_items:
        title = item.get("source_title", item.get("title", item.get("idea_title", item.get("idea", ""))))
        if not title:
            continue
        h = title_hash(title)
        normalized = normalize_title(title)

        if h in eval_hashes:
            leaks.append({"id": item.get("id", "?"), "title": title, "reason": "exact_hash_match"})
        elif title_similarity(normalized, eval_titles) >= similarity_threshold:
            leaks.append({
                "id": item.get("id", "?"),
                "title": title,
                "reason": f"title_similarity>={similarity_threshold:.2f}",
            })

    return leaks


def main() -> None:
    candidates = load_jsonl(CANDIDATES_PATH)
    if not candidates:
        print("No candidates file found at", CANDIDATES_PATH, file=sys.stderr)
        sys.exit(1)

    fingerprints = generate_fingerprints(candidates)
    save_fingerprints(fingerprints)
    print(f"Generated {len(fingerprints)} fingerprints -> {FINGERPRINTS_PATH}")

    training = load_jsonl(DRAFTS_PATH)
    if not training:
        print("No training drafts found (this is expected before P27 runs).")
        return

    leaks = check_leakage(fingerprints, training)
    if leaks:
        print(f"LEAKAGE DETECTED: {len(leaks)} items overlap", file=sys.stderr)
        for leak in leaks:
            print(f"  {leak['id']}: {leak['title']} ({leak['reason']})", file=sys.stderr)
        sys.exit(1)

    print(f"No leakage found ({len(training)} training items checked)")


if __name__ == "__main__":
    main()
