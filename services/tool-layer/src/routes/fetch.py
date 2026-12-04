"""Internal fetch endpoint."""

from typing import cast

from fastapi import APIRouter, Request
from ideacommon.errors import ServiceError
from ideacommon.sources import FetchRequest, FetchResult

from ..services.fetch import FetchService

router = APIRouter()


@router.post("/fetch")
async def fetch(payload: FetchRequest, request: Request) -> FetchResult:
    service = getattr(request.app.state, "fetch_service", None)
    if service is None:
        raise ServiceError(503, "tools_unavailable", "Tool Layer is unavailable")
    return await cast(FetchService, service).fetch(payload)
