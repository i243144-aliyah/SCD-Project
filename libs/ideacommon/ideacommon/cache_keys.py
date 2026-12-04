"""Canonical keys shared between callers of the Store cache."""

import hashlib
import json

from pydantic import JsonValue


def verdict_key(
    idea_text: str, profile_version: int, rubric_set_version: str, engine_version: str,
    config_hash: str,
) -> str:
    digest = hashlib.sha256(idea_text.encode()).hexdigest()
    return f"verdict:{digest}:{profile_version}:{rubric_set_version}:{engine_version}:{config_hash}"


def retrieval_key(query: str, filters: dict[str, JsonValue], kb_version: str) -> str:
    canonical = json.dumps(filters, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((query + canonical + kb_version).encode()).hexdigest()
