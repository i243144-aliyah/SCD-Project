"""Tests for validators feature computation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from services.validators.src.main import create_app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


def test_features_determinism(client: TestClient) -> None:
    payload = {
        "idea": {
            "title": "AI Resume Builder",
            "text": "An AI-powered resume builder with auth and payments",
        },
        "profile": {
            "skills": ["python", "react"],
            "hours_per_week": 10,
            "weeks_available": 12,
            "team_size": 1,
        },
    }
    r1 = client.post("/features", json=payload)
    r2 = client.post("/features", json=payload)
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json() == r2.json()


def test_effort_table_detection(client: TestClient) -> None:
    payload = {
        "idea": {
            "title": "Chat App",
            "text": "A realtime chat app with payments and auth",
        },
        "profile": {
            "skills": [],
            "hours_per_week": 10,
            "weeks_available": 10,
            "team_size": 1,
        },
    }
    resp = client.post("/features", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["base_hours"] > 0
    assert body["available_hours"] == 100.0


def test_skill_overlap(client: TestClient) -> None:
    payload = {
        "idea": {"title": "Test", "text": "A simple CRUD app"},
        "profile": {
            "skills": ["python", "react", "docker", "kubernetes"],
            "hours_per_week": 10,
            "weeks_available": 10,
            "team_size": 1,
        },
    }
    resp = client.post("/features", json=payload)
    assert resp.status_code == 200
    assert resp.json()["skill_overlap"] > 0


def test_risk_keyword_hits(client: TestClient) -> None:
    payload = {
        "idea": {
            "title": "Health App",
            "text": "A medical health app that processes personal data and payments for children",
        },
        "profile": {
            "skills": [],
            "hours_per_week": 10,
            "weeks_available": 10,
            "team_size": 1,
        },
    }
    resp = client.post("/features", json=payload)
    assert resp.status_code == 200
    assert resp.json()["risk_keyword_hits"] > 0
