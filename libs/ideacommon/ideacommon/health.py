"""Shared liveness, readiness and metadata routes."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from .config import Settings, load_settings
from .errors import ErrorBody, ErrorEnvelope

ReadyCheck = Callable[[], Awaitable[bool] | bool]
MODULE_IDS = {
    "ui": "M1", "gateway": "M1", "store": "M2", "orchestrator": "M3", "scouts": "M4",
    "tool-layer": "M5", "kb": "M6", "analyst": "M7", "ideation": "M8", "validators": "M9",
    "scorer": "M10", "verdict": "M11", "critic": "M12", "agentops": "M13",
}


def make_health_router(
    service_name: str, ready_checks: Sequence[ReadyCheck] = (), *,
    settings: Settings | None = None, module_id: str | None = None,
    readiness_details: Callable[[], dict[str, object]] | None = None,
) -> APIRouter:
    router = APIRouter()
    version = (settings or load_settings()).git_sha

    @router.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @router.get("/ready")
    async def ready() -> JSONResponse:
        for check in ready_checks:
            try:
                if asyncio.iscoroutinefunction(check):
                    result = await check()
                else:
                    result = await asyncio.to_thread(check)
                    if isinstance(result, Awaitable):
                        result = await result
            except Exception:  # noqa: BLE001 - dependency failures make the service unready.
                result = False
            if not result:
                error = ErrorEnvelope(error=ErrorBody(
                    code="not_ready", message="Readiness check failed",
                ))
                return JSONResponse(error.model_dump(mode="json"), status_code=503)
        details = readiness_details() if readiness_details is not None else {}
        return JSONResponse({"status": "ready", **details})

    @router.get("/meta", response_class=JSONResponse)
    async def meta() -> dict[str, str]:
        return {
            "service": service_name,
            "module_id": module_id or MODULE_IDS.get(service_name, service_name),
            "version": version,
        }

    return router
