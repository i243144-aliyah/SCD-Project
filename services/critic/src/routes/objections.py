"""Critic objection review routes."""

from __future__ import annotations

import httpx
from fastapi import APIRouter
from ideacommon.config import load_settings
from ideacommon.llm import LLMClient

from ..schemas import (
    ClaimIn,
    ObjectionResult,
    ReviewObjectionsRequest,
    ReviewObjectionsResponse,
)
from ..services.check import check_claim

router = APIRouter(tags=["critic"])


@router.post("/objections/review")
async def review_objections(req: ReviewObjectionsRequest) -> ReviewObjectionsResponse:
    settings = load_settings()
    http = httpx.AsyncClient()
    llm: LLMClient | None = None
    if settings.llm_provider != "replay" or settings.llm_record_dir is not None:
        llm = LLMClient(settings=settings, http=http)

    results: list[ObjectionResult] = []
    try:
        for obj in req.objections:
            claim = ClaimIn(
                claim_id=obj.objection_id,
                text=obj.claim,
                evidence_ids=obj.evidence_ids,
                dimension=obj.dimension,
            )
            check_result = await check_claim(claim, settings.kb_url, llm, http)
            results.append(
                ObjectionResult(
                    objection_id=obj.objection_id,
                    accepted=check_result.supported,
                    reason=check_result.reason,
                )
            )
    finally:
        await http.aclose()
        if llm is not None:
            await llm.aclose()

    return ReviewObjectionsResponse(accepted_objections=results)
