"""Tests for evaluate.py (P28)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest


def _make_test_item(score: float = 3.0, dimension: str = "risk") -> dict:
    return {
        "messages": [
            {"role": "system", "content": "You are a scoring assistant."},
            {"role": "user", "content": f"# Dimension: {dimension}\nReturn JSON."},
            {"role": "assistant", "content": json.dumps({
                "score": score,
                "confidence": 0.7,
                "reasoning": "test",
                "evidence_ids": ["card_abc#c0"],
            })},
        ]
    }


def test_extract_gold():
    from jobs.finetune.evaluate import extract_gold
    item = _make_test_item(3.5)
    gold = extract_gold(item)
    assert gold["score"] == 3.5


def test_load_test_set_rejects_stale_prompt(tmp_path: Path):
    from jobs.finetune.evaluate import load_test_set

    test_file = tmp_path / "test.jsonl"
    test_file.write_text(json.dumps(_make_test_item()) + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="current prompt"):
        load_test_set(test_file)


def test_parse_response_valid():
    from jobs.finetune.evaluate import parse_response
    text = '{"score": 2.5, "confidence": 0.6, "reasoning": "ok", "evidence_ids": []}'
    result = parse_response(text)
    assert result is not None
    assert result["score"] == 2.5


def test_parse_response_invalid():
    from jobs.finetune.evaluate import parse_response
    assert parse_response("not json at all") is None


def test_parse_response_code_block():
    from jobs.finetune.evaluate import parse_response
    text = '```json\n{"score": 1.0, "confidence": 0.5}\n```'
    result = parse_response(text)
    assert result is not None
    assert result["score"] == 1.0


def test_compute_metrics():
    from jobs.finetune.evaluate import compute_metrics
    golds = [{"score": 3.0}, {"score": 4.0}, {"score": 2.0}]
    preds = [{"score": 3.5}, {"score": 3.0}, None]
    latencies = [0.1, 0.2, 0.3]
    m = compute_metrics(preds, golds, latencies)
    assert m["n"] == 3
    assert m["valid_json_rate"] > 0
    assert m["mae"] > 0


def test_compute_metrics_all_invalid():
    from jobs.finetune.evaluate import compute_metrics
    golds = [{"score": 3.0}]
    preds = [None]
    latencies = [0.1]
    m = compute_metrics(preds, golds, latencies)
    assert m["valid_json_rate"] == 0.0


def test_find_worst_case():
    from jobs.finetune.evaluate import find_worst_case
    test_items = [_make_test_item(3.0, "risk"), _make_test_item(4.0, "feasibility")]
    golds = [{"score": 3.0}, {"score": 4.0}]
    base_preds = [{"score": 3.5}, {"score": 3.5}]
    ft_preds = [{"score": 1.0}, {"score": 4.5}]
    worst = find_worst_case(base_preds, ft_preds, golds, test_items)
    assert worst is not None
    assert worst["error_increase"] > 0


def test_write_case_study(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import jobs.finetune.evaluate as mod
    monkeypatch.setattr(mod, "CASE_STUDY_PATH", tmp_path / "case.md")
    mod.write_case_study(None)
    assert (tmp_path / "case.md").exists()


def test_modelfile_generation():
    """Verify the GGUF path constant exists."""
    from jobs.finetune.evaluate import GGUF_PATH
    assert str(GGUF_PATH).endswith("scorer-lora-v1.gguf")
