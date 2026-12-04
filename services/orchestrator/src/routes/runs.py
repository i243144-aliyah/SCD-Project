from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Header, Request, Response
from fastapi.responses import StreamingResponse
from ideacommon.errors import ServiceError
from ideacommon.schemas import RunCreate, RunState

from ..services.runs import Runs

router = APIRouter()


def controller(request: Request) -> Runs:
    runs = getattr(request.app.state, "runs", None)
    if runs is None:
        raise ServiceError(503, "events_unavailable", "Run events are unavailable")
    return cast(Runs, runs)


@router.post("/runs", status_code=202)
async def start_run(
    payload: RunCreate, request: Request, response: Response, tasks: BackgroundTasks,
) -> RunState:
    runs = controller(request)
    state = await runs.start(payload)
    response.headers["X-Run-ID"] = str(state.run_id)
    tasks.add_task(runs.evaluate, state.run_id, payload)
    return state


@router.get("/runs/{run_id}")
async def get_run(run_id: UUID, request: Request, response: Response) -> RunState:
    state = controller(request).get(run_id)
    response.headers["X-Run-ID"] = str(state.run_id)
    return state


@router.get("/runs/{run_id}/events")
async def get_events(
    run_id: UUID, request: Request,
    last_event_id: Annotated[str, Header(pattern=r"^[0-9]+-[0-9]+$")] = "0-0",
) -> StreamingResponse:
    runs = controller(request)
    runs.get(run_id)
    return StreamingResponse(
        runs.stream(run_id, last_event_id), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "X-Run-ID": str(run_id)},
    )


@router.post("/runs/{run_id}/answer")
@router.post("/runs/{run_id}/approve")
@router.post("/ideas/{idea_id}/challenge")
@router.post("/ideas/{idea_id}/whatif")
async def pending_actions() -> None:
    # TODO(P21/P23): Implement actions when the real run workflow is available.
    raise ServiceError(501, "not_implemented", "This action is not implemented yet")
