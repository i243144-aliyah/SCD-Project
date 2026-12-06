"""Pydantic schemas for the analyst service."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class NicheOut(BaseModel):
    id: str
    name: str
    size: int
    trend_slope: float | None
    trend_label: str | None
    top_terms: list[str] = Field(default_factory=list)


class GapOut(BaseModel):
    id: str
    niche_a: str
    niche_b: str
    similarity: float
    detected_at: datetime


class ClassifyRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)


class ClassifyResponse(BaseModel):
    niche_id: str | None
    niche_name: str | None
    confidence: float
    trend_growth: float = 0.0


class RefreshResponse(BaseModel):
    niches_updated: int
    gaps_found: int
    duration_ms: float
