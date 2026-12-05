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
