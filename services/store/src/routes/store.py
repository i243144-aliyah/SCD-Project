"""Internal HTTP endpoints for Store."""

from uuid import UUID

from fastapi import APIRouter
from ideacommon.errors import ServiceError
from ideacommon.schemas import ProfileUpdate, Verdict, Version
from ideacommon.store import (
    ApprovalCreate,
    ApprovalDecision,
    CacheKind,
    CacheRead,
    CacheWrite,
    Email,
    GatewayUser,
    Idea,
    IdeaCreate,
    IdeaVersion,
    IdeaVersionCreate,
    RunCreateRecord,
    RunUpdate,
    StoredApproval,
    StoredProfile,
    StoredRun,
    StoredVerdict,
    User,
    UserCreate,
    VerdictComparison,
    VersionRef,
)
from pydantic import ValidationError

from ..services.cache import Cache
from ..services.store import Store


def parse_reference(value: str) -> VersionRef:
    idea_id, _, version = value.rpartition(":")
    try:
        return VersionRef.model_validate({"idea_id": idea_id, "version": version})
    except ValidationError:
        raise ServiceError(422, "validation_error", "Use idea_id:version for comparisons") from None


def make_router(store: Store, cache: Cache) -> APIRouter:
    router = APIRouter()

    @router.post("/users", status_code=201)
    def create_user(data: UserCreate) -> User:
        return store.create_user(data)

    @router.get("/users/by-email")
    def user_by_email(email: Email) -> GatewayUser:
        return store.user_by_email(email)

    @router.get("/profiles/{user_id}")
    def get_profile(user_id: UUID) -> StoredProfile:
        return store.profile(user_id)

    @router.put("/profiles/{user_id}")
    def put_profile(user_id: UUID, data: ProfileUpdate) -> StoredProfile:
        return store.put_profile(user_id, data)

    @router.post("/ideas", status_code=201)
    def create_idea(data: IdeaCreate) -> Idea:
        return store.create_idea(data)

    @router.get("/ideas")
    def list_ideas(user_id: UUID | None = None) -> list[Idea]:
        return store.ideas(user_id)

    @router.get("/ideas/{idea_id}")
    def get_idea(idea_id: UUID) -> Idea:
        return store.idea(idea_id)

    @router.post("/ideas/{idea_id}/versions", status_code=201)
    def create_version(idea_id: UUID, data: IdeaVersionCreate) -> IdeaVersion:
        return store.create_version(idea_id, data)

    @router.get("/ideas/{idea_id}/versions")
    def list_versions(idea_id: UUID) -> list[IdeaVersion]:
        return store.versions(idea_id)

    @router.post("/runs", status_code=201)
    def create_run(data: RunCreateRecord) -> StoredRun:
        return store.create_run(data)

    @router.get("/runs")
    def list_runs(user_id: UUID | None = None) -> list[StoredRun]:
        return store.runs(user_id)

    @router.get("/runs/{run_id}")
    def get_run(run_id: UUID) -> StoredRun:
        return store.run(run_id)

    @router.patch("/runs/{run_id}")
    def patch_run(run_id: UUID, patch: RunUpdate) -> StoredRun:
        return store.patch_run(run_id, patch)

    @router.post("/verdicts", status_code=201)
    def save_verdict(data: Verdict) -> StoredVerdict:
        return store.save_verdict(data)

    @router.get("/verdicts")
    def get_verdict(idea_id: UUID, version: Version) -> StoredVerdict:
        return store.verdict(idea_id, version)

    @router.post("/approvals", status_code=201)
    def create_approval(data: ApprovalCreate) -> StoredApproval:
        return store.create_approval(data)

    @router.patch("/approvals/{approval_id}")
    def decide_approval(approval_id: UUID, data: ApprovalDecision) -> StoredApproval:
        return store.decide_approval(approval_id, data)

    @router.get("/compare")
    def compare(a: str, b: str) -> VerdictComparison:
        return store.compare(parse_reference(a), parse_reference(b))

    @router.get("/cache/{kind}/{key}")
    def read_cache(kind: CacheKind, key: str) -> CacheRead:
        return cache.get(kind, key)

    @router.put("/cache/{kind}/{key}")
    def write_cache(kind: CacheKind, key: str, data: CacheWrite) -> CacheRead:
        return cache.put(kind, key, data)

    return router
