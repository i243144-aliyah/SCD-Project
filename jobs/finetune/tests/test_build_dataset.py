"""Tests for build_dataset (P27)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest


def test_generate_enough_examples():
    from jobs.finetune.build_dataset import generate_examples
    drafts = generate_examples(max_ideas=60)
    assert len(drafts) >= 360


def test_all_dimensions_covered():
    from jobs.finetune.build_dataset import generate_examples, DIMENSIONS
    drafts = generate_examples(max_ideas=60)
    dims = {d["dimension"] for d in drafts}
    assert dims == set(DIMENSIONS)


def test_per_dimension_count():
    from jobs.finetune.build_dataset import generate_examples, DIMENSIONS
    drafts = generate_examples(max_ideas=60)
    by_dim: dict[str, int] = {}
    for d in drafts:
        by_dim[d["dimension"]] = by_dim.get(d["dimension"], 0) + 1
    for dim in DIMENSIONS:
        assert by_dim.get(dim, 0) >= 50, f"{dim} has only {by_dim.get(dim, 0)}"


def test_augmented_examples_present():
    from jobs.finetune.build_dataset import generate_examples
    drafts = generate_examples(max_ideas=10)
    augmented = [d for d in drafts if d.get("augmented")]
    assert len(augmented) > 0


def test_score_range():
    from jobs.finetune.build_dataset import generate_examples
    drafts = generate_examples(max_ideas=10)
    for d in drafts:
        assert 0 <= d["score"] <= 5
        assert 0 <= d["confidence"] <= 1


def test_ids_unique():
    from jobs.finetune.build_dataset import generate_examples
    drafts = generate_examples(max_ideas=60)
    ids = [d["id"] for d in drafts]
    assert len(ids) == len(set(ids))


def test_evidence_perturbation_remove():
    from jobs.finetune.build_dataset import make_augmented_evidence
    base = [{"card_id": "c1"}, {"card_id": "c2"}, {"card_id": "c3"}]
    result = make_augmented_evidence(base, "remove")
    assert len(result) < len(base)


def test_evidence_perturbation_duplicate():
    from jobs.finetune.build_dataset import make_augmented_evidence
    base = [{"card_id": "c1"}, {"card_id": "c2"}, {"card_id": "c3"}]
    result = make_augmented_evidence(base, "duplicate")
    assert len(result) > len(base)


def test_save_and_load(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import jobs.finetune.build_dataset as mod
    out = tmp_path / "drafts.jsonl"
    monkeypatch.setattr(mod, "DRAFTS_PATH", out)
    drafts = mod.generate_examples(max_ideas=5)
    mod.save_drafts(drafts)
    lines = out.read_text().strip().split("\n")
    assert len(lines) == len(drafts)
    for line in lines:
        item = json.loads(line)
        assert "id" in item
        assert "score" in item


def test_parse_draft_response_valid():
    from jobs.finetune.build_dataset import parse_draft_response
    text = '{"score": 3.5, "confidence": 0.8, "reasoning": "test", "evidence_ids": ["e1"]}'
    result = parse_draft_response(text)
    assert result is not None
    assert result["score"] == 3.5


def test_parse_draft_response_invalid():
    from jobs.finetune.build_dataset import parse_draft_response
    assert parse_draft_response("not json") is None
    assert parse_draft_response('{"score": 6}') is None
