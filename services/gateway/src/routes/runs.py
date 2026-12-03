from collections.abc import AsyncIterator
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Header, Request, Response
from fastapi.responses import StreamingResponse
from ideacommon.schemas import RunState, ValidateRequest

from ..services.orchestrator import Orchestrator

router = APIRouter()


def controller(request: Request) -> Orchestrator:
    return cast(Orchestrator, request.app.state.orchestrator)


# TODO(P08/P10/P21): Add gateway authentication when real validation replaces the thin slice.
@router.post("/validate", status_code=202)
async def validate(payload: ValidateRequest, request: Request, response: Response) -> RunState:
    state = await controller(request).start(payload)
    response.headers["X-Run-ID"] = str(state.run_id)
    return state


@router.get("/runs/{run_id}")
async def get_run(run_id: UUID, request: Request, response: Response) -> RunState:
    state = await controller(request).get(run_id)
    response.headers["X-Run-ID"] = str(state.run_id)
    return state


@router.get("/runs/{run_id}/events")
async def get_events(
    run_id: UUID, request: Request,
    last_event_id: Annotated[str | None, Header(pattern=r"^[0-9]+-[0-9]+$")] = None,
) -> StreamingResponse:
    upstream = await controller(request).open_events(run_id, last_event_id)

    async def stream() -> AsyncIterator[bytes]:
        try:
            async for chunk in upstream.aiter_bytes():
                yield chunk
        finally:
            await upstream.aclose()

    return StreamingResponse(
        stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "X-Run-ID": str(run_id)},
    )
