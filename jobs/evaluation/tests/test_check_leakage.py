"""Tests for check_leakage (P26)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest


def test_title_hash_deterministic():
    from jobs.evaluation.check_leakage import title_hash
    h1 = title_hash("Test Idea")
    h2 = title_hash("Test Idea")
    assert h1 == h2


def test_title_hash_case_insensitive():
    from jobs.evaluation.check_leakage import title_hash
    h1 = title_hash("Test Idea")
    h2 = title_hash("test idea")
    assert h1 == h2


def test_generate_fingerprints():
    from jobs.evaluation.check_leakage import generate_fingerprints
    candidates = [
        {"id": "eval_abc", "title": "Idea One"},
        {"id": "eval_def", "title": "Idea Two"},
    ]
    fps = generate_fingerprints(candidates)
    assert len(fps) == 2
    assert fps[0]["id"] == "eval_abc"
    assert "title_hash" in fps[0]


def test_check_leakage_no_overlap():
    from jobs.evaluation.check_leakage import check_leakage, generate_fingerprints
    candidates = [{"id": "eval_a", "title": "Alpha"}]
    training = [{"id": "t1", "title": "Beta"}]
    fps = generate_fingerprints(candidates)
    leaks = check_leakage(fps, training)
    assert len(leaks) == 0


def test_check_leakage_exact_match():
    from jobs.evaluation.check_leakage import check_leakage, generate_fingerprints
    candidates = [{"id": "eval_a", "title": "Alpha"}]
    training = [{"id": "t1", "title": "Alpha"}]
    fps = generate_fingerprints(candidates)
    leaks = check_leakage(fps, training)
    assert len(leaks) == 1
    assert leaks[0]["reason"] == "exact_hash_match"


def test_check_leakage_case_match():
    from jobs.evaluation.check_leakage import check_leakage, generate_fingerprints
    candidates = [{"id": "eval_a", "title": "Alpha"}]
    training = [{"id": "t1", "title": "ALPHA"}]
    fps = generate_fingerprints(candidates)
    leaks = check_leakage(fps, training)
    assert len(leaks) == 1


def test_check_leakage_rejects_near_duplicate_titles():
    from jobs.evaluation.check_leakage import check_leakage, generate_fingerprints

    candidates = [{"id": "eval_a", "title": "Open source project management tool"}]
    training = [{"id": "t1", "title": "Open-source project management tool"}]
    fingerprints = generate_fingerprints(candidates)

    leaks = check_leakage(fingerprints, training, similarity_threshold=0.9)

    assert len(leaks) == 1
    assert leaks[0]["reason"] == "title_similarity>=0.90"


def test_save_fingerprints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import jobs.evaluation.check_leakage as mod
    fp_path = tmp_path / "fingerprints.json"
    monkeypatch.setattr(mod, "FINGERPRINTS_PATH", fp_path)
    fps = [{"id": "eval_a", "title_hash": "abc", "title_normalized": "alpha"}]
    mod.save_fingerprints(fps)
    data = json.loads(fp_path.read_text())
    assert len(data) == 1
    assert data[0]["id"] == "eval_a"
