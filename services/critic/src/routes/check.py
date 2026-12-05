"""Critic claim-check routes."""

from __future__ import annotations

import httpx
from fastapi import APIRouter
from ideacommon.config import load_settings
from ideacommon.llm import LLMClient

from ..schemas import (
    CheckRequest,
    CheckResponse,
    ClaimResult,
)
from ..services.check import check_claim

router = APIRouter(tags=["critic"])

_http: httpx.AsyncClient | None = None
_llm: LLMClient | None = None


def _get_http() -> httpx.AsyncClient:
    global _http
    if _http is None:
        _http = httpx.AsyncClient()
    return _http


def _get_llm() -> LLMClient | None:
    global _llm
    if _llm is None:
        settings = load_settings()
        if settings.llm_provider != "replay" or settings.llm_record_dir is not None:
            _llm = LLMClient(settings=settings)
    return _llm


@router.post("/check")
async def check_claims(req: CheckRequest) -> CheckResponse:
    settings = load_settings()
    http = _get_http()
    llm = _get_llm()
    results: list[ClaimResult] = []
    for claim in req.claims:
        result = await check_claim(claim, settings.kb_url, llm, http)
        results.append(result)
    return CheckResponse(results=results)
