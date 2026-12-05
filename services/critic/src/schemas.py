"""Critic request/response schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ClaimIn(BaseModel):
    claim_id: str
    text: str
    evidence_ids: list[str] = Field(min_length=1)
    dimension: str | None = None


class CheckRequest(BaseModel):
    claims: list[ClaimIn] = Field(min_length=1)


class ClaimChecks(BaseModel):
    ids_exist: bool = True
    numbers_ok: bool = True
    overlap_ok: bool = True
    entailed: bool | None = None


class ClaimResult(BaseModel):
    claim_id: str
    supported: bool
    reason: str
    checks: ClaimChecks


class CheckResponse(BaseModel):
    results: list[ClaimResult]


class GuardInputRequest(BaseModel):
    text: str
    kind: str = "idea"


class GuardInputResponse(BaseModel):
    allowed: bool
    reasons: list[str] = Field(default_factory=list)
    sanitized: str = ""


class SanitizeRequest(BaseModel):
    text: str


class SanitizeResponse(BaseModel):
    sanitized: str
    flags: list[str] = Field(default_factory=list)


class ObjectionIn(BaseModel):
    objection_id: str
    dimension: str
    claim: str
    evidence_ids: list[str]
    severity: str


class ReviewObjectionsRequest(BaseModel):
    objections: list[ObjectionIn] = Field(min_length=1)


class ObjectionResult(BaseModel):
    objection_id: str
    accepted: bool
    reason: str


class ReviewObjectionsResponse(BaseModel):
    accepted_objections: list[ObjectionResult]


class BudgetEstimateRequest(BaseModel):
    run_id: str
    action: str
    estimate: dict[str, Any] = Field(default_factory=dict)


class BudgetEstimateResponse(BaseModel):
    needs_approval: bool
    remaining: dict[str, Any] = Field(default_factory=dict)
