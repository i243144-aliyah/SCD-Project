"""Tests for label_ui (P26)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def candidates_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    import jobs.evaluation.label_ui as mod

    cand_dir = tmp_path / "eval" / "labelled"
    cand_dir.mkdir(parents=True)
    cand_file = cand_dir / "candidates.jsonl"
    cand_file.write_text(
        json.dumps({"id": "eval_001", "title": "Test Idea", "idea_text": "text"}) + "\n"
        + json.dumps({"id": "eval_002", "title": "Test Two", "idea_text": "text2"}) + "\n"
    )
    monkeypatch.setattr(mod, "CANDIDATES_PATH", cand_file)
    monkeypatch.setattr(mod, "REPO_ROOT", tmp_path)
    return tmp_path


def test_health(candidates_dir: Path):
    from jobs.evaluation.label_ui import create_app
    app = create_app("tester", review_mode=False)
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_get_items(candidates_dir: Path):
    from jobs.evaluation.label_ui import create_app
    app = create_app("tester", review_mode=False)
    client = TestClient(app)
    resp = client.get("/api/items")
    data = resp.json()
    assert data["total"] == 2
    assert data["pending"] == 2
    assert data["next"]["id"] == "eval_001"


def test_label_item(candidates_dir: Path):
    from jobs.evaluation.label_ui import create_app
    app = create_app("tester", review_mode=False)
    client = TestClient(app)
    resp = client.post("/api/label", json={"item_id": "eval_001", "label": "GO"})
    assert resp.status_code == 200

    resp2 = client.get("/api/items")
    assert resp2.json()["pending"] == 1


def test_label_duplicate_rejected(candidates_dir: Path):
    from jobs.evaluation.label_ui import create_app
    app = create_app("tester", review_mode=False)
    client = TestClient(app)
    client.post("/api/label", json={"item_id": "eval_001", "label": "GO"})
    resp = client.post("/api/label", json={"item_id": "eval_001", "label": "PIVOT"})
    assert resp.status_code == 409


def test_review_examples_loads_real_drafts_and_shows_evidence(
    candidates_dir: Path,
) -> None:
    import jobs.evaluation.label_ui as mod

    drafts_path = candidates_dir / "data" / "finetune" / "drafts_real.jsonl"
    drafts_path.parent.mkdir(parents=True)
    draft = {
        "id": "ft2_abc",
        "idea_title": "A verified opportunity",
        "idea_text": "Context for the opportunity",
        "evidence": [{
            "id": "card_aabbccdd#c0",
            "source": "hackernews",
            "url": "https://news.ycombinator.com/item?id=1",
            "text": "Retrieved evidence text.",
        }],
        "rubric": {"anchors": {"0": "No support", "5": "Strong support"}},
        "score": 3.0,
        "confidence": 0.7,
        "reason": "Supported by evidence.",
    }
    drafts_path.write_text(json.dumps(draft) + "\n")
    checked_path = candidates_dir / "data" / "finetune" / "checked_reviewer.jsonl"
    checked_path.write_text(json.dumps({"id": "old-draft-id", "checked": True}) + "\n")

    app = mod.create_app("reviewer", review_mode=True, drafts_path=drafts_path)
    client = TestClient(app)
    items = client.get("/api/items").json()

    assert items == {"total": 1, "done": 0, "pending": 1, "next": draft}
    assert "Retrieved evidence" in client.get("/").text

    response = client.post(
        "/api/label", json={"item_id": "ft2_abc", "label": "accept"},
    )
    assert response.status_code == 200
    saved = json.loads(checked_path.read_text().splitlines()[-1])
    assert saved["checked"] is True
    assert saved["action"] == "accept"
