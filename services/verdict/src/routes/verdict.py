from fastapi import APIRouter
from ideacommon.config import Settings
from ideacommon.schemas import Verdict, VerdictRequest
from ideacommon.tracing import TraceClient

from ..services.worked_example import worked_example


def verdict_router(settings: Settings) -> APIRouter:
    router = APIRouter()

    @router.post("/verdict")
    async def evaluate(request: VerdictRequest) -> Verdict:
        async with (
            TraceClient(settings=settings) as traces,
            traces.trace_step(str(request.run_id), "verdict", "decision", step_id=3, parent_step=2),
        ):
            return worked_example(request)

    return router
