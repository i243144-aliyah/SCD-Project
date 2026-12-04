from fastapi import APIRouter
from ideacommon.config import Settings
from ideacommon.schemas import GoChange, Verdict, VerdictRequest
from ideacommon.tracing import TraceClient

from ..config import ConfigResponse, VerdictConfig
from ..engine import evaluate


def verdict_router(settings: Settings, config: VerdictConfig) -> APIRouter:
    router = APIRouter()

    @router.post("/verdict")
    async def verdict(request: VerdictRequest) -> Verdict:
        async with (
            TraceClient(settings=settings) as traces,
            traces.trace_step(request.run_id, "verdict", "decision", step_id=3, parent_step=2) as trace,
        ):
            result = evaluate(request, config)
            trace.output = {"verdict": result.verdict, "score": result.score}
            return result

    @router.post("/whatif")
    async def what_if(request: VerdictRequest) -> list[GoChange]:
        return evaluate(request, config).what_would_make_go

    @router.get("/config")
    async def get_config() -> ConfigResponse:
        return ConfigResponse(config=config, config_hash=config.config_hash)

    return router
