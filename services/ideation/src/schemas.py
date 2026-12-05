"""Ideation request/response schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ProfileInput(BaseModel):
    user_id: str = ""
    skills: list[str] = Field(default_factory=list)
    hours_per_week: float = 10
    weeks_available: float = 12
    team_size: int = 1
    compute: str = "laptop"
    goal: str = "portfolio"
    interests: list[str] = Field(default_factory=list)


class NicheInput(BaseModel):
    niche_id: str
    label: str = ""
    trend: str = "flat"
    card_count: int = 0


class GapInput(BaseModel):
    gap_id: str
    niche_a: str = ""
    niche_b: str = ""
    similarity: float = 0.0
    evidence_ids: list[str] = Field(default_factory=list)


class IdeaOut(BaseModel):
    title: str
    pitch: str = ""
    problem: str = ""
    target_user: str = ""
    core_features: list[str] = Field(default_factory=list)
    gap_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class IdeateRequest(BaseModel):
    profile: ProfileInput
    niches: list[NicheInput] = Field(default_factory=list)
    gaps: list[GapInput] = Field(default_factory=list)
    n: int = 5
    avoid_titles: list[str] = Field(default_factory=list)


class IdeateResponse(BaseModel):
    ideas: list[IdeaOut] = Field(default_factory=list)
    dropped_count: int = 0


class GapEnrichRequest(BaseModel):
    idea: IdeaOut


class GapEnrichResponse(BaseModel):
    complaints: list[str] = Field(default_factory=list)
    missing_features: list[str] = Field(default_factory=list)


class ObjectionOut(BaseModel):
    objection_id: str
    dimension: str
    claim: str
    evidence_ids: list[str] = Field(default_factory=list)
    severity: Literal["minor", "major", "fatal"] = "minor"


class SkepticRequest(BaseModel):
    idea: IdeaOut
    scores: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)


class SkepticResponse(BaseModel):
    objections: list[ObjectionOut] = Field(default_factory=list)
    dropped_count: int = 0


class ReviseRequest(BaseModel):
    idea: IdeaOut
    objections: list[ObjectionOut] = Field(default_factory=list)
    change: str = ""


class ReviseResponse(BaseModel):
    idea: IdeaOut


class SuggestCandidate(BaseModel):
    index: int
    label: str = ""
    explanation: str = ""


class SuggestRequest(BaseModel):
    idea: IdeaOut
    candidates: list[dict[str, Any]] = Field(default_factory=list)


class SuggestResponse(BaseModel):
    suggestions: list[SuggestCandidate] = Field(default_factory=list)
