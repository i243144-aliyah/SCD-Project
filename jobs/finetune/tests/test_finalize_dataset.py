"""Tests for P27 evidence, review, split, and chat-format validation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from ideacommon.config import Settings

DIMENSIONS = [
    "demand_pain", "competition", "differentiation",
    "feasibility", "risk", "learning",
]
MODEL = "qwen2.5:7b-instruct"


def _make_drafts(n_ideas: int = 30) -> list[dict[str, Any]]:
    drafts = []
    for i in range(n_ideas):
        evidence_id = f"card_{i:08x}#c0"
        for dim in DIMENSIONS:
            for augmentation in ["none", "remove", "duplicate"]:
                has_evidence = augmentation != "remove"
                drafts.append({
                    "id": f"ft2_{i}_{dim}_{augmentation}",
                    "idea_title": f"Opportunity {i}",
                    "idea_text": f"Context for opportunity {i}",
                    "source_title": f"Source {i}",
                    "idea_source": "kb",
                    "dimension": dim,
                    "augmentation": augmentation,
                    "augmented": augmentation != "none",
                    "score": 3.0,
                    "confidence": 0.7,
                    "reason": "Supported by retrieved evidence.",
                    "evidence_ids": [evidence_id] if has_evidence else [],
                    "features": {"available_hours": 500},
                    "evidence": [{
                        "id": evidence_id,
                        "text": "Retrieved KB text.",
                        "source": "hackernews",
                        "url": "https://news.ycombinator.com/item?id=1",
                    }] if has_evidence else [],
                    "messages": [
                        {
                            "role": "system",
                            "content": "Score using scorer_prompt@v2 and rubric v1.",
                        },
                        {"role": "user", "content": "IDEA and retrieved evidence."},
                    ],
                    "rubric": {"anchors": {"0": "No support", "5": "Strong support"}},
                    "prompt_version": "scorer_prompt@v2",
                    "model": MODEL,
                })
    return drafts


def _checked(drafts: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        draft["id"]: {"id": draft["id"], "action": "accept", "checked": True}
        for draft in drafts[:70]
    }


def test_validate_drafts_requires_checked_real_evidence() -> None:
    from jobs.finetune.finalize_dataset import validate_drafts

    drafts = _make_drafts()
    checked = _checked(drafts)
    evidence_ids = {f"card_{i:08x}#c0" for i in range(30)}
    errors, usable = validate_drafts(
        drafts, checked, ["unrelated evaluation title"], evidence_ids, MODEL,
    )
    assert len(usable) == 540
    assert not errors


def test_validate_rejects_near_duplicate_eval_title() -> None:
    from jobs.finetune.finalize_dataset import validate_drafts

    drafts = _make_drafts()
    drafts[0]["source_title"] = "Source 0x"
    errors, _ = validate_drafts(
        drafts, _checked(drafts), ["source 0"], set(), MODEL,
    )
    assert any("LEAKAGE" in error for error in errors)


def test_validate_rejects_bad_score_and_unknown_evidence() -> None:
    from jobs.finetune.finalize_dataset import validate_drafts

    drafts = _make_drafts()
    drafts[0]["score"] = 7.0
    drafts[1]["evidence_ids"] = ["card_ffffffff#c0"]
    drafts[1]["evidence"] = [{
        "id": "card_ffffffff#c0",
        "text": "No such ID in KB.",
        "source": "hackernews",
        "url": "https://news.ycombinator.com/item?id=999",
    }]
    errors, _ = validate_drafts(
        drafts, _checked(drafts), ["unrelated"], set(), MODEL,
    )
    assert any("INVALID SCORE" in error for error in errors)
    assert any("UNKNOWN KB EVIDENCE" in error for error in errors)


def test_validate_rejects_duplicate_draft_ids() -> None:
    from jobs.finetune.finalize_dataset import validate_drafts

    drafts = _make_drafts()
    drafts.append(dict(drafts[0]))
    errors, _ = validate_drafts(
        drafts, _checked(drafts), ["unrelated"], set(), MODEL,
    )
    assert any("DUPLICATE DRAFT ID" in error for error in errors)


def test_finalize_uses_human_edits_to_score_and_confidence() -> None:
    from jobs.finetune.finalize_dataset import validate_drafts

    drafts = _make_drafts()
    draft = drafts[0]
    checked = {
        draft["id"]: {
            "id": draft["id"],
            "action": "edit",
            "checked": True,
            "score": 4.5,
            "confidence": 0.9,
        },
    }

    errors, usable = validate_drafts(
        drafts, checked, ["unrelated"], {draft["evidence_ids"][0]}, MODEL,
    )

    updated = next(item for item in usable if item["id"] == draft["id"])
    assert updated["score"] == 4.5
    assert updated["confidence"] == 0.9
    assert not any("INVALID SCORE" in error for error in errors)


def test_split_by_idea_has_checked_only_test_rows_and_no_overlap() -> None:
    from jobs.finetune.finalize_dataset import split_by_idea

    drafts = _make_drafts()
    checked = _checked(drafts)
    train, val, test = split_by_idea(drafts, checked)
    assert all(item["id"] in checked for item in test)
    train_ideas = {item["idea_title"] for item in train}
    val_ideas = {item["idea_title"] for item in val}
    test_ideas = {item["idea_title"] for item in test}
    assert not (train_ideas & val_ideas)
    assert not (train_ideas & test_ideas)
    assert not (val_ideas & test_ideas)
    assert len(train) + len(val) + len(test) < len(drafts)


def test_chat_format_uses_inference_prompt_and_real_evidence_citation() -> None:
    from jobs.finetune.finalize_dataset import to_chat_format

    draft = _make_drafts(1)[0]
    chat = to_chat_format(draft)
    assert [message["role"] for message in chat["messages"]] == [
        "system", "user", "assistant",
    ]
    assistant = json.loads(chat["messages"][2]["content"])
    assert assistant["evidence_ids"] == draft["evidence_ids"]
    assert assistant["reason"] == draft["reason"]


def test_dry_run_reports_missing_review_and_does_not_write(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jobs.finetune.finalize_dataset as finalizer

    drafts_path = tmp_path / "drafts.jsonl"
    drafts = _make_drafts(30)
    drafts_path.write_text("".join(json.dumps(item) + "\n" for item in drafts))
    fingerprints_path = tmp_path / "fingerprints.json"
    fingerprints_path.write_text(json.dumps([{
        "id": "eval_1",
        "title_hash": "unused",
        "title_normalized": "unrelated",
    }]))
    monkeypatch.setattr(finalizer, "DRAFTS_PATH", drafts_path)
    monkeypatch.setattr(finalizer, "CHECKED_DIR", tmp_path)
    monkeypatch.setattr(finalizer, "FINGERPRINTS_PATH", fingerprints_path)
    monkeypatch.setattr(
        finalizer, "load_settings",
        lambda: Settings(_env_file=None, llm_model_large=MODEL),
    )
    monkeypatch.setattr("sys.argv", ["finalize_dataset", "--dry-run"])

    with pytest.raises(SystemExit) as exit_info:
        finalizer.main()

    output = capsys.readouterr().out
    assert exit_info.value.code == 1
    assert "[DRY RUN] 0 checked; need >= 60" in output
    assert "Evidence IDs were not queried against the live KB" in output
    assert not (tmp_path / "train.jsonl").exists()
