"""Schemas for hybrid KB search and evidence validation."""

from pydantic import BaseModel, Field


class SearchResult(BaseModel):
    id: str
    card_id: str
    name: str
    summary: str
    text: str
    source: str
    url: str
    score: float


class EvidenceValidationRequest(BaseModel):
    ids: list[str] = Field(max_length=10_000)


class EvidenceValidationResponse(BaseModel):
    valid_ids: list[str]
    invalid_ids: list[str]
