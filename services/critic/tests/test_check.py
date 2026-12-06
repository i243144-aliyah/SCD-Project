"""Tests for critic claim-check and objection-review endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from ideacommon.config import Settings

from services.critic.src.main import create_app
from services.critic.src.routes import budget as budget_routes


@pytest.fixture()
def client() -> TestClient:
    app = create_app()
    return TestClient(app)


def test_check_missing_evidence(client: TestClient) -> None:
    resp = client.post("/check", json={
        "claims": [{
            "claim_id": "c1",
            "text": "The market is growing 20% year over year",
            "evidence_ids": ["card_abcd1234#c0"],
        }],
    })
    assert resp.status_code == 200
    results = resp.json()["results"]
    assert len(results) == 1
    assert results[0]["supported"] is False
    assert "unknown_evidence" in results[0]["reason"]


def test_check_no_kb_url(client: TestClient) -> None:
    resp = client.post("/check", json={
        "claims": [{
            "claim_id": "c2",
            "text": "Users want faster delivery",
            "evidence_ids": ["card_00001111#c0"],
        }],
    })
    assert resp.status_code == 200
    assert resp.json()["results"][0]["supported"] is False


def test_objections_review_no_kb(client: TestClient) -> None:
    resp = client.post("/objections/review", json={
        "objections": [{
            "objection_id": "obj1",
            "dimension": "demand_pain",
            "claim": "Market is saturated",
            "evidence_ids": ["card_aabb0011#c0"],
            "severity": "major",
        }],
    })
    assert resp.status_code == 200
    results = resp.json()["accepted_objections"]
    assert len(results) == 1
    assert results[0]["objection_id"] == "obj1"


def test_budget_estimate(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        budget_routes, "load_settings",
        lambda: Settings(_env_file=None),  # type: ignore[call-arg]
    )
    resp = client.post("/budget/estimate", json={
        "run_id": "run-test-budget",
        "action": "score",
        "estimate": {"tokens": 1000},
    })
    assert resp.status_code == 200
    body = resp.json()
    assert "needs_approval" in body
    assert "remaining" in body
