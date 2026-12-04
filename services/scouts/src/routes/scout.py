"""On-demand Scout API."""

from typing import cast

from fastapi import APIRouter, Request
from ideacommon.errors import ServiceError
from ideacommon.scouts import ScoutRequest, ScoutResult

from ..services.scout import Scouts

router = APIRouter()


@router.post("/scout")
async def scout(payload: ScoutRequest, request: Request) -> ScoutResult:
    controller = getattr(request.app.state, "scouts", None)
    if controller is None:
        raise ServiceError(503, "scouts_unavailable", "Scouts are unavailable")
    return await cast(Scouts, controller).run(payload)
