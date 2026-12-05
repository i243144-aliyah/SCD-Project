"""Validators request/response schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ProfileInput(BaseModel):
    skills: list[str] = Field(default_factory=list)
    hours_per_week: float = 10
    weeks_available: float = 12
    team_size: int = 1
    compute: str = "laptop"
    goal: str = "portfolio"


class IdeaInput(BaseModel):
    title: str = ""
    text: str


class FeaturesRequest(BaseModel):
    idea: IdeaInput
    profile: ProfileInput


class EvidenceCandidate(BaseModel):
    id: str
    text: str
    source: str = ""
    url: str = ""
    score: float = 0.0


class FeaturesResponse(BaseModel):
    n_sources: int = 0
    n_platforms: int = 0
    complaint_count: int = 0
    trend_growth: float = 0.0
    niche_label: str = "unknown"
    competitor_count: int = 0
    max_similarity: float = 0.0
    competitor_strength: float = 0.0
    skill_overlap: float = 0.0
    available_hours: float = 0.0
    base_hours: float = 0.0
    risk_keyword_hits: int = 0
    evidence: dict[str, list[EvidenceCandidate]] = Field(default_factory=dict)


class ScorerRunRequest(BaseModel):
    idea: IdeaInput
    profile: ProfileInput
    features: dict[str, Any] = Field(default_factory=dict)
    evidence: list[EvidenceCandidate] = Field(default_factory=list)


class DimensionScoreOut(BaseModel):
    dimension: str
    score: float | None = None
    confidence: float = 0.0
    evidence_ids: list[str] = Field(default_factory=list)
    reason: str = ""
    abstained: bool = False
    rubric_version: str = ""
    model: str = ""
    extras: dict[str, Any] = Field(default_factory=dict)


class GateInputsRequest(BaseModel):
    features: dict[str, Any] = Field(default_factory=dict)
    scores: list[DimensionScoreOut] = Field(default_factory=list)


class DuplicateOut(BaseModel):
    flag: bool = False
    product: str | None = None


class GateInputsResponse(BaseModel):
    n_sources: int = 0
    n_platforms: int = 0
    estimated_hours: float = 0.0
    available_hours: float = 0.0
    blockers: list[str] = Field(default_factory=list)
    duplicate: DuplicateOut = Field(default_factory=DuplicateOut)
