from collections.abc import AsyncIterator
from typing import Protocol
from uuid import UUID, uuid4

import httpx
from ideacommon.config import Settings
from ideacommon.errors import ServiceError
from ideacommon.schemas import EventType, RunCreate, RunEvent, RunState, Verdict
from ideacommon.tracing import TraceClient
from pydantic import JsonValue, ValidationError
from redis.exceptions import RedisError

from .demo_scores import demo_verdict_request


class Events(Protocol):
    async def append(self, event: RunEvent) -> None: ...
    async def read(self, run_id: UUID, cursor: str) -> list[tuple[str, RunEvent]]: ...


class Runs:
    def __init__(self, settings: Settings, events: Events, http: httpx.AsyncClient) -> None:
        self.settings = settings
        self.events = events
        self.http = http
        # TODO(P08/P10/P21): Replace in-memory runs with persistent orchestration state.
        self.states: dict[UUID, RunState] = {}

    async def start(self, request: RunCreate) -> RunState:
        state = RunState(run_id=uuid4(), status="running")
        try:
            await self.publish(state.run_id, "run_started", {"kind": request.kind})
        except RedisError:
            raise ServiceError(503, "events_unavailable", "Run events are unavailable") from None
        self.states[state.run_id] = state
        return state

    def get(self, run_id: UUID) -> RunState:
        if run_id not in self.states:
            raise ServiceError(404, "run_not_found", "Run not found")
        return self.states[run_id]

    async def evaluate(self, run_id: UUID, request: RunCreate) -> None:
        try:
            async with (
                TraceClient(settings=self.settings) as traces,
                traces.trace_step(
                    str(run_id), "orchestrator", "tool_call", tool="verdict",
                    step_id=2, parent_step=1,
                ),
            ):
                base = self.settings.verdict_url
                if not base:
                    raise ServiceError(503, "verdict_unavailable", "Verdict service unavailable")
                response = await self.http.post(
                    f"{base.rstrip('/')}/verdict", json=demo_verdict_request(run_id, request).model_dump(mode="json"),
                    headers={"X-Run-ID": str(run_id)},
                )
                response.raise_for_status()
                verdict = Verdict.model_validate_json(response.content)
                if verdict.run_id != str(run_id):
                    raise ServiceError(502, "run_id_mismatch", "Verdict run ID did not match")
                await self.publish(run_id, "verdict", verdict.model_dump(mode="json"))
                await self.publish(run_id, "done")
                self.states[run_id] = RunState(run_id=run_id, status="done", verdict=verdict)
        except (httpx.HTTPError, ValidationError, RedisError, ServiceError):
            self.states[run_id] = RunState(run_id=run_id, status="error")
            try:
                await self.publish(run_id, "error", {"message": "Validation could not finish"})
            except RedisError:
                # The status endpoint can still report the error while Redis is unavailable.
                return

    async def publish(
        self, run_id: UUID, kind: EventType, data: dict[str, JsonValue] | None = None,
    ) -> None:
        await self.events.append(RunEvent(run_id=str(run_id), type=kind, data=data or {}))

    async def stream(self, run_id: UUID, cursor: str) -> AsyncIterator[str]:
        while True:
            entries = await self.events.read(run_id, cursor)
            if not entries:
                if self.get(run_id).status in {"done", "error"}:
                    return
                yield ": keepalive\n\n"
            for entry_id, event in entries:
                cursor = entry_id
                yield f"id: {cursor}\nevent: {event.type}\ndata: {event.model_dump_json()}\n\n"
                if event.type in {"done", "error"}:
                    return
