"""Tests for challenge, whatif, compare routes."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from services.orchestrator.src.main import create_app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


def test_challenge_defended(client: TestClient) -> None:
    resp = client.post("/ideas/idea_001/challenge", json={
        "version": 1,
        "dimension": "competition",
        "claim_text": "No real competitors",
    })
    assert resp.status_code == 200
    assert resp.json()["outcome"] == "defended"


def test_whatif_returns_next_version(client: TestClient) -> None:
    resp = client.post("/ideas/idea_001/whatif", json={
        "version": 1,
        "change_index": 0,
    })
    assert resp.status_code == 200
    assert resp.json()["version"] == 2


def test_versions_list(client: TestClient) -> None:
    resp = client.get("/ideas/idea_001/versions")
    assert resp.status_code == 200
    assert len(resp.json()) >= 1


def test_ideas_list(client: TestClient) -> None:
    resp = client.get("/ideas")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_compare(client: TestClient) -> None:
    resp = client.get("/compare", params={"a": "idea_001:1", "b": "idea_001:2"})
    assert resp.status_code == 200
    body = resp.json()
    assert "a" in body
    assert "b" in body
    assert "deltas" in body
