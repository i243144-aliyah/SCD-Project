import asyncio

import httpx
import pytest
from fastapi import FastAPI, Request

from services.validators.src.schemas import IdeaInput, ProfileInput
from services.validators.src.services.scorers import run_scorers


@pytest.mark.asyncio
async def test_scorer_requests_are_serialized() -> None:
    app = FastAPI()
    active = 0
    max_active = 0

    @app.post("/score")
    async def score(request: Request) -> dict[str, object]:
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        try:
            payload = await request.json()
            await asyncio.sleep(0.01)
            return {
                "dimension": payload["rubric_id"],
                "score": 3.0,
                "confidence": 0.8,
                "evidence_ids": [],
            }
        finally:
            active -= 1

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://scorer.test",
    ) as http:
        scores = await run_scorers(
            "http://scorer.test",
            IdeaInput(text="A test idea"),
            ProfileInput(),
            {},
            {},
            http,
        )

    assert max_active == 1
    assert {score.dimension for score in scores} == {
        "demand_pain", "competition", "differentiation",
        "feasibility", "learning", "risk",
    }
