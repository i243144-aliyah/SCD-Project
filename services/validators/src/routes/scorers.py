"""Validators scorer-run and gate-inputs routes."""

from __future__ import annotations

import httpx
from fastapi import APIRouter
from ideacommon.config import load_settings

from ..schemas import (
    DimensionScoreOut,
    GateInputsRequest,
    GateInputsResponse,
    ScorerRunRequest,
)
from ..services.gate_inputs import compute_gate_inputs
from ..services.scorers import run_scorers

router = APIRouter(tags=["validators"])

_http: httpx.AsyncClient | None = None


def _get_http() -> httpx.AsyncClient:
    global _http
    if _http is None:
        _http = httpx.AsyncClient()
    return _http


@router.post("/scorers/{scorer}/run")
async def run_scorer(scorer: str, req: ScorerRunRequest) -> list[DimensionScoreOut]:
    settings = load_settings()
    evidence_map = {"all": req.evidence}
    return await run_scorers(
        settings.scorer_url, req.idea, req.profile, req.features, evidence_map, _get_http(),
    )


@router.post("/gate_inputs")
async def gate_inputs_endpoint(req: GateInputsRequest) -> GateInputsResponse:
    return compute_gate_inputs(req.features, req.scores)
