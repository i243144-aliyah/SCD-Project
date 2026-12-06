"""Scorer request/response schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    id: str
    text: str
    source: str = "retrieved"


class IdeaInput(BaseModel):
    title: str
    text: str


class ScoreRequest(BaseModel):
    rubric_id: str
    idea: IdeaInput
    profile: dict[str, Any] | None = None
    evidence: list[EvidenceItem] = Field(default_factory=list)
    features: dict[str, Any] = Field(default_factory=dict)


class Blocker(BaseModel):
    name: str
    reason: str
    evidence_ids: list[str] = Field(default_factory=list)


class DuplicateResult(BaseModel):
    flag: bool = False
    product: str | None = None
    similar_card_id: str | None = None


class ScoreResponse(BaseModel):
    dimension: str
    score: float | None = None
    confidence: float = 0.0
    evidence_ids: list[str] = Field(default_factory=list)
    reason: str = ""
    abstained: bool = False
    rubric_version: str = ""
    model: str = ""
    extras: dict[str, Any] = Field(default_factory=dict)
