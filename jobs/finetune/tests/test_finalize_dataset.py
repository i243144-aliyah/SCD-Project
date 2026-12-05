"""Tests for finalize_dataset (P27)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

DIMENSIONS = [
    "demand_pain", "competition", "differentiation",
    "feasibility", "risk", "learning",
]


def _make_drafts(n_ideas: int = 30) -> list[dict]:
    drafts = []
    for i in range(n_ideas):
        for dim in DIMENSIONS:
            for aug in ["none", "remove", "duplicate"]:
                drafts.append({
                    "id": f"ft_{i}_{dim}_{aug}",
                    "idea_title": f"Idea {i}",
                    "dimension": dim,
                    "augmentation": aug,
                    "augmented": aug != "none",
                    "score": 3.0,
                    "confidence": 0.7,
                    "reasoning": "test",
                    "evidence_ids": [f"card_{i}#c0"],
                    "profile_goal": "startup",
                    "n_evidence": 1,
                })
    return drafts


def test_validate_drafts_pass():
    from jobs.finetune.finalize_dataset import validate_drafts
    drafts = _make_drafts(30)
    checked = {d["id"]: {"id": d["id"], "action": "accept"} for d in drafts[:70]}
    errors, usable = validate_drafts(drafts, checked, set())
    assert len(usable) >= 300
    blocking = [e for e in errors if e.startswith(("LEAKAGE", "INSUFFICIENT"))]
    assert not blocking


def test_validate_rejects_leakage():
    from jobs.finetune.finalize_dataset import validate_drafts, title_hash
    drafts = _make_drafts(30)
    fingerprints = {title_hash("Idea 0")}
    errors, usable = validate_drafts(drafts, {}, fingerprints)
    leak_errors = [e for e in errors if "LEAKAGE" in e]
    assert len(leak_errors) > 0


def test_validate_rejects_bad_score():
    from jobs.finetune.finalize_dataset import validate_drafts
    drafts = [{"id": "bad", "idea_title": "X", "dimension": "risk", "score": 7.0, "confidence": 0.5}]
    errors, usable = validate_drafts(drafts, {}, set())
    assert any("INVALID SCORE" in e for e in errors)


def test_validate_insufficient_checks():
    from jobs.finetune.finalize_dataset import validate_drafts
    drafts = _make_drafts(30)
    errors, usable = validate_drafts(drafts, {}, set())
    assert any("INSUFFICIENT CHECKS" in e for e in errors)


def test_split_by_idea_no_overlap():
    from jobs.finetune.finalize_dataset import split_by_idea
    drafts = _make_drafts(30)
    checked = {d["id"]: {"id": d["id"]} for d in drafts[:70]}
    train, val, test = split_by_idea(drafts, checked)

    train_ideas = {d["idea_title"] for d in train}
    val_ideas = {d["idea_title"] for d in val}
    test_ideas = {d["idea_title"] for d in test}

    assert not (train_ideas & val_ideas)
    assert not (train_ideas & test_ideas)
    assert not (val_ideas & test_ideas)
    assert len(train) + len(val) + len(test) == len(drafts)


def test_chat_format():
    from jobs.finetune.finalize_dataset import to_chat_format
    draft = {
        "id": "ft_test",
        "idea_title": "Test Idea",
        "dimension": "risk",
        "score": 2.5,
        "confidence": 0.6,
        "reasoning": "Some risk found",
        "evidence_ids": ["card_abc#c0"],
    }
    chat = to_chat_format(draft)
    assert "messages" in chat
    assert len(chat["messages"]) == 3
    assert chat["messages"][0]["role"] == "system"
    assert chat["messages"][1]["role"] == "user"
    assert chat["messages"][2]["role"] == "assistant"
    assistant = json.loads(chat["messages"][2]["content"])
    assert assistant["score"] == 2.5


def test_finalize_dry_run_reports_missing_checks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import jobs.finetune.finalize_dataset as mod
    drafts_path = tmp_path / "drafts.jsonl"
    drafts = _make_drafts(30)
    with drafts_path.open("w") as f:
        for d in drafts:
            f.write(json.dumps(d) + "\n")

    monkeypatch.setattr(mod, "DRAFTS_PATH", drafts_path)
    monkeypatch.setattr(mod, "CHECKED_DIR", tmp_path)
    monkeypatch.setattr(mod, "FINGERPRINTS_PATH", tmp_path / "none.json")
    monkeypatch.setattr(mod, "OUTPUT_DIR", tmp_path / "out")

    monkeypatch.setattr("sys.argv", ["finalize_dataset", "--dry-run"])
    mod.main()
