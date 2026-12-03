from time import perf_counter
from uuid import UUID

import httpx
from ideacommon.config import Settings
from ideacommon.errors import ServiceError
from ideacommon.schemas import RunCreate, RunState, TraceRecord, ValidateRequest
from ideacommon.tracing import TraceClient
from pydantic import ValidationError


class Orchestrator:
    def __init__(self, settings: Settings, http: httpx.AsyncClient) -> None:
        self.settings = settings
        self.http = http

    async def start(self, payload: ValidateRequest) -> RunState:
        start = perf_counter()
        request = RunCreate(kind="validate", **payload.model_dump())
        result = await self.request("POST", "/runs", json=request.model_dump(mode="json"))
        state = self.parse_state(result)
        # TODO(P08/P10/P21): Replace the thin-slice trace step IDs with run instrumentation.
        async with TraceClient(settings=self.settings) as traces:
            await traces.record(TraceRecord(
                run_id=str(state.run_id), step_id=1, agent="gateway", kind="tool_call",
                tool="orchestrator", latency_ms=(perf_counter() - start) * 1000,
            ))
        return state

    async def get(self, run_id: UUID) -> RunState:
        response = await self.request("GET", f"/runs/{run_id}", run_id=run_id)
        return self.parse_state(response, run_id=run_id)

    async def open_events(self, run_id: UUID, cursor: str | None) -> httpx.Response:
        headers = {"X-Run-ID": str(run_id), "Accept": "text/event-stream"}
        if cursor is not None:
            headers["Last-Event-ID"] = cursor
        request = self.http.build_request("GET", self.url(f"/runs/{run_id}/events"), headers=headers)
        try:
            response = await self.http.send(request, stream=True)
        except httpx.HTTPError:
            raise ServiceError(502, "orchestrator_unavailable", "Orchestrator unavailable") from None
        try:
            self.check_response(response)
            if not response.headers.get("Content-Type", "").startswith("text/event-stream"):
                raise ServiceError(502, "invalid_event_stream", "Invalid event stream")
        except ServiceError:
            await response.aclose()
            raise
        return response

    async def request(
        self, method: str, path: str, *, json: object = None, run_id: UUID | None = None,
    ) -> httpx.Response:
        headers = {"X-Run-ID": str(run_id)} if run_id is not None else None
        try:
            response = await self.http.request(method, self.url(path), json=json, headers=headers)
        except httpx.HTTPError:
            raise ServiceError(502, "orchestrator_unavailable", "Orchestrator unavailable") from None
        self.check_response(response)
        return response

    def url(self, path: str) -> str:
        base = self.settings.orchestrator_url
        if not base:
            raise ServiceError(503, "orchestrator_unavailable", "Orchestrator unavailable")
        return base.rstrip("/") + path

    @staticmethod
    def parse_state(response: httpx.Response, *, run_id: UUID | None = None) -> RunState:
        try:
            state = RunState.model_validate_json(response.content)
        except ValidationError:
            raise ServiceError(502, "invalid_run_state", "Invalid orchestrator response") from None
        if run_id is not None and state.run_id != run_id:
            raise ServiceError(502, "run_id_mismatch", "Orchestrator run ID did not match")
        return state

    @staticmethod
    def check_response(response: httpx.Response) -> None:
        if response.status_code == 404:
            raise ServiceError(404, "run_not_found", "Run not found")
        if not response.is_success:
            raise ServiceError(502, "orchestrator_failed", "Orchestrator request failed")
