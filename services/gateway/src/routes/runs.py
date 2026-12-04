"""FastAPI routes for the public Gateway."""

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from ideacommon.errors import ServiceError
from ideacommon.gateway import (
    AnswerInput,
    ApproveInput,
    ChallengeInput,
    Credentials,
    DiscoverInput,
    ProfileWrite,
    PublicRun,
    RunAccepted,
    TokenResponse,
    ValidateInput,
    WhatIfInput,
)
from ideacommon.store import Idea, IdeaVersion, StoredProfile, User, VerdictComparison, VersionRef
from pydantic import JsonValue, ValidationError

from ..services.auth import Sessions
from ..services.gateway import Gateway

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


def gateway(request: Request) -> Gateway:
    state = getattr(request.app.state, "gateway", None)
    if state is None:
        raise ServiceError(503, "gateway_unavailable", "Gateway is unavailable")
    return cast(Gateway, state)


def sessions(request: Request) -> Sessions:
    gateway(request)
    return cast(Sessions, request.app.state.sessions)


async def auth_limit(request: Request) -> None:
    address = request.client.host if request.client else "unknown"
    await gateway(request).rate(f"ip:{address}", 10)


async def authenticated(
    request: Request,
    credential: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UUID:
    user = sessions(request).verify(credential.credentials if credential else None)
    await gateway(request).rate(f"user:{user}", 60)
    return user


ActiveUser = Annotated[UUID, Depends(authenticated)]


ComparisonReference = Annotated[str, Query(max_length=47, pattern=r"^[0-9A-Fa-f-]{36}:[0-9]{1,10}$")]


def reference(value: str) -> VersionRef:
    idea_id, _, version = value.rpartition(":")
    try:
        return VersionRef.model_validate({"idea_id": idea_id, "version": version})
    except ValidationError:
        raise ServiceError(422, "validation_error", "Use idea_id:version for comparisons") from None


@router.post("/auth/register", status_code=201, dependencies=[Depends(auth_limit)])
async def register(payload: Credentials, request: Request) -> User:
    return await sessions(request).register(payload)


@router.post("/auth/login", dependencies=[Depends(auth_limit)])
async def login(payload: Credentials, request: Request) -> TokenResponse:
    return await sessions(request).login(payload)


@router.get("/profile")
async def profile(request: Request, user: ActiveUser) -> StoredProfile:
    return await gateway(request).profile(user)


@router.put("/profile")
async def update_profile(payload: ProfileWrite, request: Request, user: ActiveUser) -> StoredProfile:
    return await gateway(request).profile(user, payload)


@router.post("/validate", status_code=202)
async def validate(payload: ValidateInput, request: Request, user: ActiveUser) -> RunAccepted:
    run_id = await gateway(request).start(user, payload)
    request.state.run_id = str(run_id)
    return RunAccepted(run_id=run_id)


@router.post("/discover", status_code=202)
async def discover(payload: DiscoverInput, request: Request, user: ActiveUser) -> RunAccepted:
    run_id = await gateway(request).start(user, payload)
    request.state.run_id = str(run_id)
    return RunAccepted(run_id=run_id)


@router.get("/runs/{run_id}")
async def run_status(run_id: UUID, request: Request, user: ActiveUser) -> PublicRun:
    return await gateway(request).public_run(user, run_id)


@router.get("/runs/{run_id}/events")
async def events(
    run_id: UUID, request: Request, user: ActiveUser,
    last_event_id: Annotated[str, Header(pattern=r"^[0-9]{1,20}-[0-9]{1,20}$")] = "0-0",
) -> StreamingResponse:
    controller = gateway(request)
    run = await controller.owned_run(user, run_id)
    controller.state()
    return StreamingResponse(
        controller.stream(run, last_event_id), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/runs/{run_id}/answer")
async def answer(run_id: UUID, payload: AnswerInput, request: Request, user: ActiveUser) -> JsonValue:
    controller = gateway(request)
    await controller.owned_run(user, run_id)
    return await controller.action(f"/runs/{run_id}/answer", payload, run_id)


@router.post("/runs/{run_id}/approve")
async def approve(run_id: UUID, payload: ApproveInput, request: Request, user: ActiveUser) -> JsonValue:
    controller = gateway(request)
    await controller.owned_run(user, run_id)
    return await controller.action(f"/runs/{run_id}/approve", payload, run_id)


@router.post("/ideas/{idea_id}/challenge")
async def challenge(idea_id: UUID, payload: ChallengeInput, request: Request, user: ActiveUser) -> JsonValue:
    controller = gateway(request)
    await controller.owned_idea(user, idea_id)
    return await controller.action(f"/ideas/{idea_id}/challenge", payload)


@router.post("/ideas/{idea_id}/whatif")
async def what_if(idea_id: UUID, payload: WhatIfInput, request: Request, user: ActiveUser) -> JsonValue:
    controller = gateway(request)
    await controller.owned_idea(user, idea_id)
    return await controller.action(f"/ideas/{idea_id}/whatif", payload)


@router.get("/ideas")
async def ideas(request: Request, user: ActiveUser) -> list[Idea]:
    return await gateway(request).ideas(user)


@router.get("/ideas/{idea_id}/versions")
async def versions(idea_id: UUID, request: Request, user: ActiveUser) -> list[IdeaVersion]:
    return await gateway(request).versions(user, idea_id)


@router.get("/compare")
async def compare(a: ComparisonReference, b: ComparisonReference, request: Request, user: ActiveUser) -> VerdictComparison:
    return await gateway(request).compare(user, reference(a), reference(b))
