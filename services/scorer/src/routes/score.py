"""Scorer routes: POST /score."""

from __future__ import annotations

from typing import Any, cast

from fastapi import APIRouter, Request
from ideacommon.config import load_settings
from ideacommon.llm import LLMClient

from ..schemas import ScoreRequest, ScoreResponse
from ..services.finetuned import FineTunedScorer
from ..services.scoring import score_idea

router = APIRouter(tags=["scorer"])

_llm: LLMClient | None = None


def _get_llm() -> LLMClient:
    global _llm
    if _llm is None:
        _llm = LLMClient()
    return _llm


@router.post("/score")
async def score_endpoint(req: ScoreRequest, request: Request) -> ScoreResponse:
    settings = load_settings()
    llm = _get_llm()
    return await score_idea(
        req, llm, settings, cast(FineTunedScorer, request.app.state.finetuned),
    )


@router.get("/backends")
async def backends(request: Request) -> dict[str, Any]:
    import os
    backend = os.environ.get("SCORER_BACKEND", "ollama_base")
    settings = load_settings()
    finetuned = cast(FineTunedScorer, request.app.state.finetuned)
    available = []
    if backend == "finetuned":
        available.append(f"finetuned ({finetuned.health_details()['finetuned']})")
    available.append(f"ollama_base ({settings.llm_model_agent})")
    available.append(f"ollama_large ({settings.llm_model_large})")
    return {"backends": available, "primary": backend}
