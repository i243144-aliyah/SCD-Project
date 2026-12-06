"""Tests for scorer service: replay fixtures, fallback, abstain, extras."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from ideacommon.config import Settings

from services.scorer.src.main import create_app
from services.scorer.src.schemas import ScoreRequest
from services.scorer.src.services.finetuned import FineTunedScorer
from services.scorer.src.services.rubrics import load_rubrics
from services.scorer.src.services.scoring import score_idea


@pytest.fixture(autouse=True)
def _load_rubrics() -> None:
    load_rubrics()


@pytest.fixture()
def client() -> TestClient:
    app = create_app()
    return TestClient(app)


def _mock_llm_result(output: dict[str, Any], model: str = "qwen2.5:3b-instruct") -> MagicMock:
    result = MagicMock()
    result.text = json.dumps(output)
    result.model = model
    result.tokens_in = 100
    result.tokens_out = 50
    result.cost_usd = 0.001
    result.latency_ms = 200
    result.cache_hit = False
    return result


def test_valid_score(client: TestClient) -> None:
    output = {
        "score": 3.5,
        "confidence": 0.8,
        "evidence_ids": ["card_aabb0011#c0"],
        "reason": "Clear demand signals",
    }
    with patch("services.scorer.src.routes.score._get_llm") as mock_get:
        mock_llm = AsyncMock()
        mock_llm.complete = AsyncMock(return_value=_mock_llm_result(output))
        mock_get.return_value = mock_llm

        resp = client.post("/score", json={
            "rubric_id": "demand_pain",
            "idea": {"title": "Test Idea", "text": "An app for farmers markets"},
            "evidence": [{"id": "card_aabb0011#c0", "text": "Growing market demand"}],
            "features": {},
        })
    assert resp.status_code == 200
    body = resp.json()
    assert body["dimension"] == "demand_pain"
    assert body["score"] == 3.5
    assert body["confidence"] == 0.8
    assert body["abstained"] is False


def test_invalid_json_then_retry(client: TestClient) -> None:
    good_output = {
        "score": 2.0,
        "confidence": 0.6,
        "evidence_ids": ["card_aabb0011#c0"],
        "reason": "Some demand",
    }
    with patch("services.scorer.src.routes.score._get_llm") as mock_get:
        mock_llm = AsyncMock()
        bad_result = MagicMock()
        bad_result.text = "not valid json {"
        bad_result.model = "qwen2.5:3b-instruct"
        mock_llm.complete = AsyncMock(
            side_effect=[bad_result, _mock_llm_result(good_output)],
        )
        mock_get.return_value = mock_llm

        resp = client.post("/score", json={
            "rubric_id": "demand_pain",
            "idea": {"title": "Test", "text": "Some idea text here"},
            "evidence": [{"id": "card_aabb0011#c0", "text": "Evidence text"}],
        })
    assert resp.status_code == 200
    body = resp.json()
    assert body["score"] == 2.0


def test_all_failures_then_abstain(client: TestClient) -> None:
    with patch("services.scorer.src.routes.score._get_llm") as mock_get:
        mock_llm = AsyncMock()
        bad = MagicMock()
        bad.text = "garbage"
        bad.model = "qwen2.5:3b-instruct"
        mock_llm.complete = AsyncMock(return_value=bad)
        mock_get.return_value = mock_llm

        resp = client.post("/score", json={
            "rubric_id": "demand_pain",
            "idea": {"title": "Test", "text": "Some idea text"},
            "evidence": [{"id": "card_aabb0011#c0", "text": "Evidence"}],
        })
    assert resp.status_code == 200
    body = resp.json()
    assert body["abstained"] is True


def test_hallucinated_evidence_id_dropped(client: TestClient) -> None:
    output = {
        "score": 3.0,
        "confidence": 0.7,
        "evidence_ids": ["card_aabb0011#c0", "card_fake1234#c9"],
        "reason": "Demand exists",
    }
    with patch("services.scorer.src.routes.score._get_llm") as mock_get:
        mock_llm = AsyncMock()
        mock_llm.complete = AsyncMock(return_value=_mock_llm_result(output))
        mock_get.return_value = mock_llm

        resp = client.post("/score", json={
            "rubric_id": "demand_pain",
            "idea": {"title": "Test", "text": "Some idea"},
            "evidence": [{"id": "card_aabb0011#c0", "text": "Real evidence"}],
        })
    assert resp.status_code == 200
    body = resp.json()
    assert "card_fake1234#c9" not in body["evidence_ids"]
    assert "card_aabb0011#c0" in body["evidence_ids"]


def test_abstain_when_no_valid_evidence(client: TestClient) -> None:
    output = {
        "score": 3.0,
        "confidence": 0.7,
        "evidence_ids": ["card_fake0000#c0"],
        "reason": "Some reason",
    }
    with patch("services.scorer.src.routes.score._get_llm") as mock_get:
        mock_llm = AsyncMock()
        mock_llm.complete = AsyncMock(return_value=_mock_llm_result(output))
        mock_get.return_value = mock_llm

        resp = client.post("/score", json={
            "rubric_id": "demand_pain",
            "idea": {"title": "Test", "text": "Some idea"},
            "evidence": [{"id": "card_real0000#c0", "text": "Real evidence"}],
        })
    assert resp.status_code == 200
    body = resp.json()
    assert body["abstained"] is True
    assert body["score"] is None
    assert body["confidence"] == 0.0


def test_competition_extras_duplicate(client: TestClient) -> None:
    output = {
        "score": 4.0,
        "confidence": 0.9,
        "evidence_ids": ["card_aabb0011#c0"],
        "reason": "Highly competitive",
        "duplicate": {"flag": True, "product": "Uber", "similar_card_id": "card_aabb0011"},
    }
    with patch("services.scorer.src.routes.score._get_llm") as mock_get:
        mock_llm = AsyncMock()
        mock_llm.complete = AsyncMock(return_value=_mock_llm_result(output))
        mock_get.return_value = mock_llm

        resp = client.post("/score", json={
            "rubric_id": "competition",
            "idea": {"title": "Ridesharing", "text": "Another Uber clone"},
            "evidence": [{"id": "card_aabb0011#c0", "text": "Uber has 70% market share"}],
        })
    assert resp.status_code == 200
    body = resp.json()
    assert body["extras"]["duplicate"]["flag"] is True


def test_feasibility_extras(client: TestClient) -> None:
    output = {
        "score": 3.0,
        "confidence": 0.7,
        "evidence_ids": ["card_aabb0011#c0"],
        "reason": "Feasible",
        "complexity_multiplier": 1.2,
        "estimated_hours": 120,
    }
    with patch("services.scorer.src.routes.score._get_llm") as mock_get:
        mock_llm = AsyncMock()
        mock_llm.complete = AsyncMock(return_value=_mock_llm_result(output))
        mock_get.return_value = mock_llm

        resp = client.post("/score", json={
            "rubric_id": "feasibility",
            "idea": {"title": "SaaS", "text": "Dashboard with auth"},
            "evidence": [{"id": "card_aabb0011#c0", "text": "Standard stack"}],
        })
    assert resp.status_code == 200
    body = resp.json()
    assert body["extras"]["complexity_multiplier"] == 1.2
    assert body["extras"]["estimated_hours"] == 120


def test_risk_extras_blockers(client: TestClient) -> None:
    output = {
        "score": 4.0,
        "confidence": 0.8,
        "evidence_ids": ["card_aabb0011#c0"],
        "reason": "Significant risks",
        "blockers": [{"name": "FDA approval", "reason": "Medical device", "evidence_ids": ["card_aabb0011#c0"]}],
    }
    with patch("services.scorer.src.routes.score._get_llm") as mock_get:
        mock_llm = AsyncMock()
        mock_llm.complete = AsyncMock(return_value=_mock_llm_result(output))
        mock_get.return_value = mock_llm

        resp = client.post("/score", json={
            "rubric_id": "risk",
            "idea": {"title": "MedTech", "text": "Medical device startup"},
            "evidence": [{"id": "card_aabb0011#c0", "text": "FDA requires 510k"}],
        })
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["extras"]["blockers"]) == 1


def test_rubric_not_found(client: TestClient) -> None:
    resp = client.post("/score", json={
        "rubric_id": "nonexistent_rubric",
        "idea": {"title": "Test", "text": "Some idea"},
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["abstained"] is True
    assert "not found" in body["reason"]


def test_backends_endpoint(client: TestClient) -> None:
    resp = client.get("/backends")
    assert resp.status_code == 200
    body = resp.json()
    assert "backends" in body
    assert "primary" in body


@pytest.mark.asyncio
async def test_unavailable_finetuned_model_falls_back_to_base(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SCORER_BACKEND", "finetuned")
    request = ScoreRequest.model_validate({
        "rubric_id": "demand_pain",
        "idea": {"title": "Test", "text": "A useful product"},
        "evidence": [{"id": "card_aabb0011#c0", "text": "Users need this"}],
    })
    output = {
        "score": 3.0,
        "confidence": 0.7,
        "evidence_ids": ["card_aabb0011#c0"],
        "reason": "Evidence shows demand",
    }
    llm = AsyncMock()
    llm.complete = AsyncMock(return_value=_mock_llm_result(output))
    scorer = FineTunedScorer(Settings(), model_path=tmp_path / "missing.gguf")

    response = await score_idea(
        request,
        llm,
        Settings(llm_model_agent="agent-model", llm_model_large="large-model"),
        scorer,
    )

    assert response.score == 3.0
    assert llm.complete.await_args.kwargs["model"] == "agent-model"
