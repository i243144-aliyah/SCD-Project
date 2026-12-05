"""Challenge, what-if, compare, and history routes."""

from __future__ import annotations

from typing import Any, cast

from fastapi import APIRouter, Request
from ideacommon.errors import ServiceError
from pydantic import BaseModel, Field

from ..services.runs import Runs

router = APIRouter()


def controller(request: Request) -> Runs:
    runs = getattr(request.app.state, "runs", None)
    if runs is None:
        raise ServiceError(503, "events_unavailable", "Run events are unavailable")
    return cast(Runs, runs)


class ChallengeRequest(BaseModel):
    version: int = 1
    dimension: str = ""
    claim_id: str | None = None
    claim_text: str | None = None


class ChallengeResponse(BaseModel):
    outcome: str = "defended"
    verdict: dict[str, Any] = Field(default_factory=dict)


class WhatIfRequest(BaseModel):
    version: int = 1
    change_index: int = 0


class WhatIfResponse(BaseModel):
    run_id: str = ""
    version: int = 2
    change_note: str = ""


class CompareItem(BaseModel):
    idea_id: str = ""
    version: int = 1
    verdict: str = ""
    weighted_score: float = 0.0
    dimensions: dict[str, Any] = Field(default_factory=dict)


class CompareResponse(BaseModel):
    a: CompareItem = Field(default_factory=CompareItem)
    b: CompareItem = Field(default_factory=CompareItem)
    deltas: dict[str, float] = Field(default_factory=dict)


class IdeaHistoryItem(BaseModel):
    idea_id: str = ""
    title: str = ""
    latest_version: int = 1
    latest_verdict: str = ""


@router.post("/ideas/{idea_id}/challenge")
async def challenge_claim(
    idea_id: str,
    req: ChallengeRequest,
) -> ChallengeResponse:
    # TODO(P23-full): critic /check, evidence removal, engine re-run
    return ChallengeResponse(outcome="defended", verdict={})


@router.post("/ideas/{idea_id}/whatif")
async def whatif(
    idea_id: str,
    req: WhatIfRequest,
) -> WhatIfResponse:
    # TODO(P23-full): ideation /revise, validate workflow with re-run
    return WhatIfResponse(
        run_id="",
        version=req.version + 1,
        change_note=f"What-if change index {req.change_index}",
    )


@router.get("/ideas/{idea_id}/versions")
async def get_versions(idea_id: str) -> list[dict[str, Any]]:
    # TODO(P23-full): fetch from store
    return [{"idea_id": idea_id, "version": 1, "verdict": "pending"}]


@router.get("/ideas")
async def list_ideas() -> list[IdeaHistoryItem]:
    # TODO(P23-full): fetch from store
    return []


@router.get("/compare")
async def compare(a: str = "", b: str = "") -> CompareResponse:
    # TODO(P23-full): fetch from store and compute deltas
    return CompareResponse()
