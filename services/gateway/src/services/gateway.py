"""Public request coordination, ownership, and limits."""

import logging
from collections.abc import AsyncIterator
from typing import Protocol
from uuid import UUID, uuid4

from ideacommon.config import Settings
from ideacommon.errors import ServiceError
from ideacommon.gateway import DiscoverInput, GuardDecision, ProfileWrite, PublicRun, ValidateInput
from ideacommon.internal_http import InternalHTTP
from ideacommon.schemas import Profile, RunCreate, RunEvent, RunState, Verdict
from ideacommon.store import (
    Idea,
    IdeaVersion,
    StoredProfile,
    StoredRun,
    VerdictComparison,
    VersionRef,
)
from pydantic import BaseModel, JsonValue, TypeAdapter, ValidationError
from redis.exceptions import RedisError

TERMINAL = {"done", "error"}
logger = logging.getLogger(__name__)


class RunRedis(Protocol):
    async def rate(self, key: str, limit: int, request_id: UUID) -> int: ...
    async def reserve(self, user_id: UUID, run_id: UUID) -> bool: ...
    async def active(self, user_id: UUID) -> set[str]: ...
    async def release(self, user_id: UUID, *run_ids: str) -> None: ...
    async def last(self, run_id: UUID) -> tuple[str, dict[str, str]] | None: ...
    async def read(self, run_id: UUID, cursor: str) -> list[tuple[str, dict[str, str]]]: ...


def rate_error(retry: int) -> ServiceError:
    return ServiceError(429, "rate_limit", "Request limit reached", headers={"Retry-After": str(retry)})


def missing() -> ServiceError:
    return ServiceError(404, "not_found", "Record was not found")


def stream_id(value: str) -> tuple[int, int]:
    first, second = value.split("-")
    return int(first), int(second)


class Gateway:
    def __init__(
        self, settings: Settings, store: InternalHTTP, orchestrator: InternalHTTP,
        critic: InternalHTTP, redis: RunRedis | None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.orchestrator = orchestrator
        self.critic = critic
        self.redis = redis

    def state(self) -> RunRedis:
        if self.redis is None:
            raise ServiceError(503, "redis_unavailable", "Request coordination is unavailable")
        return self.redis

    async def rate(self, key: str, limit: int) -> None:
        try:
            delay = await self.state().rate(key, limit, uuid4())
        except RedisError:
            raise ServiceError(503, "redis_unavailable", "Request coordination is unavailable") from None
        if delay:
            raise rate_error(delay)

    async def profile(self, user_id: UUID, payload: ProfileWrite | None = None) -> StoredProfile:
        response = await self.store.request(
            "PUT" if payload is not None else "GET", f"/profiles/{user_id}",
            json=payload.model_dump(mode="json") if payload is not None else None,
        )
        return self.store.parse(response, TypeAdapter(StoredProfile))

    async def owned_run(self, user_id: UUID, run_id: UUID) -> StoredRun:
        response = await self.store.request("GET", f"/runs/{run_id}", run_id=run_id)
        run = self.store.parse(response, TypeAdapter(StoredRun))
        if run.user_id != user_id:
            raise missing()
        return run

    async def owned_idea(self, user_id: UUID, idea_id: UUID) -> Idea:
        response = await self.store.request("GET", f"/ideas/{idea_id}")
        idea = self.store.parse(response, TypeAdapter(Idea))
        if idea.user_id != user_id:
            raise missing()
        return idea

    async def guard(self, payload: BaseModel) -> None:
        if self.settings.input_guard_enabled:
            try:
                response = await self.critic.request("POST", "/guard/input", json=payload.model_dump(mode="json"))
                result = self.critic.parse(response, TypeAdapter(GuardDecision))
            except ServiceError:
                raise ServiceError(503, "guard_unavailable", "Input guard unavailable") from None
            if not result.allowed:
                raise ServiceError(422, "input_blocked", "Input was blocked")

    async def start(self, user_id: UUID, payload: ValidateInput | DiscoverInput) -> UUID:
        profile = Profile.model_validate((await self.profile(user_id)).model_dump(exclude={"updated_at"}))
        await self.guard(payload)
        run_id = uuid4()
        redis = self.state()
        try:
            reserved = await redis.reserve(user_id, run_id)
            if not reserved:
                slots = await redis.active(user_id)
                response = await self.store.request("GET", "/runs", params={"user_id": str(user_id)})
                terminal = [
                    str(run.id) for run in self.store.parse(response, TypeAdapter(list[StoredRun]))
                    if run.status in TERMINAL and str(run.id) in slots
                ]
                await redis.release(user_id, *terminal)
                if not await redis.reserve(user_id, run_id):
                    raise rate_error(15)
        except RedisError:
            raise ServiceError(503, "redis_unavailable", "Request coordination is unavailable") from None

        stored = False
        submitted = False
        try:
            if isinstance(payload, ValidateInput):
                response = await self.store.request("POST", "/ideas", json={
                    "user_id": str(user_id), "title": payload.title, "source": "own",
                }, run_id=run_id)
                idea = self.store.parse(response, TypeAdapter(Idea))
                response = await self.store.request("POST", f"/ideas/{idea.id}/versions", json={
                    "text": payload.idea_text,
                }, run_id=run_id)
                version = self.store.parse(response, TypeAdapter(IdeaVersion))
                request = RunCreate(
                    kind="validate", run_id=run_id, profile=profile, idea_id=idea.id,
                    idea_version=version.version, idea_text=payload.idea_text,
                )
            else:
                request = RunCreate(
                    kind="discover", run_id=run_id, profile=profile,
                    niche=payload.niche, notes=payload.notes,
                )
            response = await self.store.request("POST", "/runs", json={
                "id": str(run_id), "user_id": str(user_id), "kind": request.kind,
                "idea_id": str(request.idea_id) if request.idea_id else None,
                "idea_version": request.idea_version, "state": {
                    "profile": profile.model_dump(mode="json"),
                    "niche": request.niche, "notes": request.notes,
                },
            }, run_id=run_id)
            stored = True
            self.store.parse(response, TypeAdapter(StoredRun))
            submitted = True
            started = await self.orchestrator.request(
                "POST", "/runs", json=request.model_dump(mode="json"), run_id=run_id,
            )
            if self.orchestrator.parse(started, TypeAdapter(RunState)).run_id != run_id:
                raise ServiceError(502, "run_id_mismatch", "Orchestrator returned a different run")
        except ServiceError as exc:
            # A timed-out request may have reached the orchestrator. Its terminal write
            # will release the slot. Releasing here could allow more than five active runs.
            if submitted and exc.status_code == 502:
                raise
            if stored:
                try:
                    await self.store.request("PATCH", f"/runs/{run_id}", json={"status": "error"}, run_id=run_id)
                except ServiceError:
                    logger.warning("Could not mark the rejected run as failed")
            try:
                await redis.release(user_id, str(run_id))
            except RedisError:
                logger.warning("Could not release the rejected run slot")
            raise
        return run_id

    async def public_run(self, user_id: UUID, run_id: UUID) -> PublicRun:
        run = await self.owned_run(user_id, run_id)
        verdict = run.result.get("verdict") if isinstance(run.result, dict) else None
        parsed = Verdict.model_validate(verdict) if verdict is not None else None
        return PublicRun(run_id=run.id, status=run.status, result=run.result, verdict=parsed)

    async def events(self, run: StoredRun, cursor: str) -> AsyncIterator[str]:
        redis = self.state()
        last = await redis.last(run.id)
        if last and stream_id(last[0]) <= stream_id(cursor):
            event = RunEvent.model_validate_json(last[1]["event"])
            if event.type in TERMINAL:
                return
        while True:
            entries = await redis.read(run.id, cursor)
            if not entries:
                if run.status in TERMINAL:
                    return
                yield ": heartbeat\n\n"
            for entry_id, fields in entries:
                cursor = entry_id
                event = RunEvent.model_validate_json(fields["event"])
                if event.run_id != str(run.id):
                    raise ValueError("stream event run mismatch")
                yield f"id: {cursor}\nevent: {event.type}\ndata: {event.model_dump_json()}\n\n"
                if event.type in TERMINAL:
                    return

    async def stream(self, run: StoredRun, cursor: str) -> AsyncIterator[str]:
        try:
            async for frame in self.events(run, cursor):
                yield frame
        except (RedisError, ValidationError, ValueError, KeyError):
            event = RunEvent(run_id=str(run.id), type="error", data={"message": "Event stream unavailable"})
            yield f"event: error\ndata: {event.model_dump_json()}\n\n"

    async def ideas(self, user_id: UUID) -> list[Idea]:
        response = await self.store.request("GET", "/ideas", params={"user_id": str(user_id)})
        return [idea for idea in self.store.parse(response, TypeAdapter(list[Idea])) if idea.user_id == user_id]

    async def versions(self, user_id: UUID, idea_id: UUID) -> list[IdeaVersion]:
        await self.owned_idea(user_id, idea_id)
        response = await self.store.request("GET", f"/ideas/{idea_id}/versions")
        return self.store.parse(response, TypeAdapter(list[IdeaVersion]))

    async def compare(self, user_id: UUID, a: VersionRef, b: VersionRef) -> VerdictComparison:
        await self.owned_idea(user_id, a.idea_id)
        await self.owned_idea(user_id, b.idea_id)
        response = await self.store.request("GET", "/compare", params={
            "a": f"{a.idea_id}:{a.version}", "b": f"{b.idea_id}:{b.version}",
        })
        return self.store.parse(response, TypeAdapter(VerdictComparison))

    async def action(self, path: str, data: BaseModel, run_id: UUID | None = None) -> JsonValue:
        await self.guard(data)
        response = await self.orchestrator.request(
            "POST", path, json=data.model_dump(mode="json"), run_id=run_id,
        )
        return self.orchestrator.parse(response, TypeAdapter(JsonValue))
