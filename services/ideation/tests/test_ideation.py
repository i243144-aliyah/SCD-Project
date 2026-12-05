"""Tests for ideation service."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from services.ideation.src.schemas import (
    GapInput,
    IdeaOut,
    IdeateRequest,
    NicheInput,
    ProfileInput,
    ReviseRequest,
    SkepticRequest,
)
from services.ideation.src.services.ideate import _validate_idea, generate_ideas
from services.ideation.src.services.revise import revise_idea
from services.ideation.src.services.skeptic import run_skeptic


def _make_profile() -> ProfileInput:
    return ProfileInput(
        skills=["python", "react"],
        hours_per_week=20,
        weeks_available=12,
        team_size=1,
    )


def test_validate_idea_requires_valid_gaps() -> None:
    valid_gaps = {"gap_abc123"}
    raw: dict[str, Any] = {
        "title": "Test Idea",
        "pitch": "A test",
        "gap_ids": ["gap_nonexistent"],
        "evidence_ids": ["card_aabb0011#c0"],
    }
    assert _validate_idea(raw, valid_gaps, set()) is None

    raw["gap_ids"] = ["gap_abc123"]
    result = _validate_idea(raw, valid_gaps, set())
    assert result is not None
    assert result.gap_ids == ["gap_abc123"]


def test_validate_idea_rejects_avoid_titles() -> None:
    valid_gaps = {"gap_abc123"}
    raw: dict[str, Any] = {
        "title": "Uber Clone",
        "gap_ids": ["gap_abc123"],
        "evidence_ids": [],
    }
    assert _validate_idea(raw, valid_gaps, {"uber clone"}) is None


@pytest.mark.asyncio
async def test_generate_ideas_no_llm() -> None:
    req = IdeateRequest(
        profile=_make_profile(),
        niches=[NicheInput(niche_id="n1", label="SaaS")],
        gaps=[GapInput(gap_id="gap_1", niche_a="n1", niche_b="n2")],
        n=3,
    )
    http = AsyncMock()
    result = await generate_ideas(req, None, None, http)
    assert result.ideas == []


@pytest.mark.asyncio
async def test_skeptic_drops_objections_without_evidence() -> None:
    import json
    raw_objections = [
        {"objection_id": "o1", "dimension": "risk", "claim": "No moat", "evidence_ids": ["card_aabb0011#c0"], "severity": "major"},
        {"objection_id": "o2", "dimension": "risk", "claim": "Bad claim", "evidence_ids": [], "severity": "minor"},
        {"objection_id": "o3", "dimension": "feasibility", "claim": "Too hard", "severity": "fatal"},
    ]

    class FakeResult:
        text = json.dumps(raw_objections)

    async def fake_complete(messages: Any) -> FakeResult:
        return FakeResult()

    req = SkepticRequest(
        idea=IdeaOut(title="Test", pitch="A test idea", gap_ids=["gap_1"], evidence_ids=["card_aabb0011#c0"]),
        scores=[],
        evidence=[{"id": "card_aabb0011#c0", "text": "Some evidence"}],
    )
    result = await run_skeptic(req, fake_complete)
    assert len(result.objections) == 1
    assert result.objections[0].objection_id == "o1"
    assert result.dropped_count == 2


@pytest.mark.asyncio
async def test_revise_returns_original_on_no_llm() -> None:
    idea = IdeaOut(
        title="Test",
        pitch="A test",
        gap_ids=["gap_1"],
        evidence_ids=["card_aabb0011#c0"],
    )
    req = ReviseRequest(idea=idea, change="make it better")
    result = await revise_idea(req, None)
    assert result.idea.title == "Test"
