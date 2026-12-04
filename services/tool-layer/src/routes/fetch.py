"""Internal fetch endpoint."""

from typing import cast

from fastapi import APIRouter, Request
from ideacommon.errors import ServiceError
from ideacommon.sources import FetchRequest, FetchResult, KnownCardSources

from ..services.fetch import FetchService

router = APIRouter()


@router.post("/fetch")
async def fetch(payload: FetchRequest, request: Request) -> FetchResult | KnownCardSources:
    service = getattr(request.app.state, "fetch_service", None)
    if service is None:
        raise ServiceError(503, "tools_unavailable", "Tool Layer is unavailable")
    controller = cast(FetchService, service)
    if payload.operation == "known_cards":
        return await controller.known_cards(payload)
    return await controller.fetch(payload)
