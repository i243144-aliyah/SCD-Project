"""Ideation routes: /ideate, /gap_enrich, /skeptic, /revise, /suggest."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter
from ideacommon.config import load_settings
from ideacommon.llm import LLMClient

from ..schemas import (
    GapEnrichRequest,
    GapEnrichResponse,
    IdeateRequest,
    IdeateResponse,
    ReviseRequest,
    ReviseResponse,
    SkepticRequest,
    SkepticResponse,
    SuggestCandidate,
    SuggestRequest,
    SuggestResponse,
)
from ..services.ideate import generate_ideas
from ..services.revise import revise_idea, suggest_changes
from ..services.skeptic import run_skeptic

router = APIRouter(tags=["ideation"])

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


async def _llm_complete(messages: list[dict[str, str]]) -> Any:
    llm = _get_llm()
    if llm is None:
        return None
    return await llm.complete(messages)


@router.post("/ideate")
async def ideate(req: IdeateRequest) -> IdeateResponse:
    settings = load_settings()
    llm = _get_llm()
    complete = llm.complete if llm else None
    return await generate_ideas(req, settings.kb_url, complete, _get_http())


@router.post("/gap_enrich")
async def gap_enrich(req: GapEnrichRequest) -> GapEnrichResponse:
    return GapEnrichResponse(complaints=[], missing_features=[])


@router.post("/skeptic")
async def skeptic(req: SkepticRequest) -> SkepticResponse:
    llm = _get_llm()
    complete = llm.complete if llm else None
    return await run_skeptic(req, complete)


@router.post("/revise")
async def revise(req: ReviseRequest) -> ReviseResponse:
    llm = _get_llm()
    complete = llm.complete if llm else None
    return await revise_idea(req, complete)


@router.post("/suggest")
async def suggest(req: SuggestRequest) -> SuggestResponse:
    llm = _get_llm()
    complete = llm.complete if llm else None
    raw = await suggest_changes(req.idea, req.candidates, complete)
    suggestions = [
        SuggestCandidate(
            index=int(s.get("index", i)),
            label=str(s.get("label", "")),
            explanation=str(s.get("explanation", "")),
        )
        for i, s in enumerate(raw)
    ]
    return SuggestResponse(suggestions=suggestions)
