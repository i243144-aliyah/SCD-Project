"""Tests for gate_inputs computation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from services.validators.src.main import create_app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


def test_gate_inputs_counts(client: TestClient) -> None:
    resp = client.post("/gate_inputs", json={
        "features": {
            "n_platforms": 2,
            "base_hours": 40.0,
            "available_hours": 100.0,
        },
        "scores": [
            {
                "dimension": "demand_pain",
                "score": 3.0,
                "confidence": 0.8,
                "evidence_ids": ["card_aabb0011#c0", "card_ccdd0022#c1"],
            },
            {
                "dimension": "competition",
                "score": 2.0,
                "confidence": 0.7,
                "evidence_ids": ["card_aabb0011#c0"],
            },
            {
                "dimension": "risk",
                "score": 1.0,
                "confidence": 0.9,
                "evidence_ids": ["card_eeff0033#c0"],
                "extras": {"blockers": []},
            },
        ],
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["n_sources"] >= 2
    assert body["n_platforms"] == 2
    assert body["available_hours"] == 100.0


def test_gate_inputs_blockers(client: TestClient) -> None:
    resp = client.post("/gate_inputs", json={
        "features": {"n_platforms": 1, "base_hours": 20.0, "available_hours": 50.0},
        "scores": [
            {
                "dimension": "risk",
                "score": 4.0,
                "confidence": 0.8,
                "evidence_ids": ["card_aabb0011#c0"],
                "extras": {
                    "blockers": [
                        {"name": "FDA approval", "reason": "medical device", "evidence_ids": []},
                    ],
                },
            },
        ],
    })
    assert resp.status_code == 200
    assert "FDA approval" in resp.json()["blockers"]


def test_gate_inputs_duplicate(client: TestClient) -> None:
    resp = client.post("/gate_inputs", json={
        "features": {"n_platforms": 1, "base_hours": 10.0, "available_hours": 50.0},
        "scores": [
            {
                "dimension": "competition",
                "score": 4.0,
                "confidence": 0.9,
                "evidence_ids": ["card_aabb0011#c0"],
                "extras": {"duplicate": {"flag": True, "product": "Uber"}},
            },
        ],
    })
    assert resp.status_code == 200
    assert resp.json()["duplicate"]["flag"] is True
    assert resp.json()["duplicate"]["product"] == "Uber"


def test_scorer_failure_does_not_crash(client: TestClient) -> None:
    resp = client.post("/gate_inputs", json={
        "features": {"n_platforms": 0, "base_hours": 0, "available_hours": 0},
        "scores": [],
    })
    assert resp.status_code == 200
