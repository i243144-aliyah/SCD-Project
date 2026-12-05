"""Validators feature-computation route."""

from __future__ import annotations

import httpx
from fastapi import APIRouter
from ideacommon.config import load_settings

from ..schemas import FeaturesRequest, FeaturesResponse
from ..services.features import compute_features

router = APIRouter(tags=["validators"])

_http: httpx.AsyncClient | None = None


def _get_http() -> httpx.AsyncClient:
    global _http
    if _http is None:
        _http = httpx.AsyncClient()
    return _http


@router.post("/features")
async def features_endpoint(req: FeaturesRequest) -> FeaturesResponse:
    settings = load_settings()
    return await compute_features(
        req, settings.kb_url, settings.analyst_url, _get_http(),
    )
