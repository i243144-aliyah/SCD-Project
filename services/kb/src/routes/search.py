"""Hybrid search and evidence validation routes."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Query
from ideacommon.config import Settings

from jobs.ingestion.ingestion.embeddings import LocalEncoder

from ..repositories.search import existing_evidence_ids, hybrid_search, nearest_cards
from ..search_schemas import EvidenceValidationRequest, EvidenceValidationResponse, SearchResult

VectorEncoder = Callable[[list[str]], list[list[float]]]


def make_router(settings: Settings, encoder: VectorEncoder | None = None) -> APIRouter:
    router = APIRouter()
    query_encoder = encoder or LocalEncoder()

    async def encode(text: str) -> list[float]:
        vectors = await asyncio.to_thread(query_encoder, [text])
        if len(vectors) != 1 or len(vectors[0]) != 384:
            raise ValueError("KB query encoder must return one 384-dimensional vector")
        return vectors[0]

    @router.get("/search", response_model=list[SearchResult])
    async def search(
        q: Annotated[str, Query(min_length=1, max_length=2_000)],
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> list[SearchResult]:
        embedding = await encode(q)
        rows = await hybrid_search(settings.database_url, q, embedding, limit)
        return [SearchResult.model_validate(row) for row in rows]

    @router.get("/neighbors", response_model=list[SearchResult])
    async def neighbors(
        q: Annotated[str, Query(min_length=1, max_length=500)],
        limit: Annotated[int, Query(ge=1, le=20)] = 5,
    ) -> list[SearchResult]:
        embedding = await encode(q)
        rows = await nearest_cards(settings.database_url, embedding, limit)
        return [SearchResult.model_validate(row) for row in rows]

    @router.post("/evidence/validate", response_model=EvidenceValidationResponse)
    async def validate_evidence(
        request: EvidenceValidationRequest,
    ) -> EvidenceValidationResponse:
        valid = await existing_evidence_ids(settings.database_url, request.ids)
        return EvidenceValidationResponse(
            valid_ids=[evidence_id for evidence_id in request.ids if evidence_id in valid],
            invalid_ids=[evidence_id for evidence_id in request.ids if evidence_id not in valid],
        )

    return router
