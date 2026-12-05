"""Tests for make_candidates (P26)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest


def test_generate_candidates_count():
    from jobs.evaluation.make_candidates import generate_candidates
    candidates = generate_candidates()
    assert len(candidates) >= 36


def test_candidate_ids_unique():
    from jobs.evaluation.make_candidates import generate_candidates
    candidates = generate_candidates()
    ids = [c["id"] for c in candidates]
    assert len(ids) == len(set(ids))


def test_candidate_has_required_fields():
    from jobs.evaluation.make_candidates import generate_candidates
    candidates = generate_candidates()
    for c in candidates:
        assert "id" in c
        assert "title" in c
        assert "idea_text" in c
        assert "profile" in c
        assert "intended_category" in c
        assert c["intended_category"] in {"GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"}


def test_category_coverage():
    from jobs.evaluation.make_candidates import generate_candidates
    candidates = generate_candidates()
    categories = {c["intended_category"] for c in candidates}
    assert categories == {"GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"}


def test_category_balance():
    from jobs.evaluation.make_candidates import generate_candidates
    candidates = generate_candidates()
    by_cat: dict[str, int] = {}
    for c in candidates:
        by_cat[c["intended_category"]] = by_cat.get(c["intended_category"], 0) + 1
    for cat, count in by_cat.items():
        assert count >= 5, f"{cat} has only {count} candidates, need >= 5"


def test_profile_coverage():
    from jobs.evaluation.make_candidates import generate_candidates, PROFILES
    candidates = generate_candidates()
    profile_goals = {c["profile"]["goal"] for c in candidates}
    expected_goals = {p["goal"] for p in PROFILES}
    assert expected_goals <= profile_goals


def test_candidate_id_format():
    from jobs.evaluation.make_candidates import candidate_id
    cid = candidate_id("Test Idea Title")
    assert cid.startswith("eval_")
    assert len(cid) == 13  # eval_ + 8 hex chars


def test_write_and_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import jobs.evaluation.make_candidates as mod
    out = tmp_path / "candidates.jsonl"
    monkeypatch.setattr(mod, "CANDIDATES_PATH", out)
    mod.main()
    lines = out.read_text().strip().split("\n")
    assert len(lines) >= 36
    for line in lines:
        item = json.loads(line)
        assert "id" in item
