"""Versioning and data integrity rules for the internal Store API."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

from ideacommon.errors import ServiceError
from ideacommon.schemas import Dimension, ProfileUpdate, Verdict
from ideacommon.store import (
    ApprovalCreate,
    ApprovalDecision,
    DimensionComparison,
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

from ..repositories.store import (
    ConstraintViolation,
    DatabaseUnavailable,
    Record,
    StoreRepository,
    StoreTransaction,
)


def required(row: Record | None, entity: str) -> Record:
    if row is None:
        raise ServiceError(404, "not_found", f"{entity} was not found")
    return row


class Store:
    def __init__(self, repository: StoreRepository) -> None:
        self.repository = repository

    @contextmanager
    def transaction(self) -> Iterator[StoreTransaction]:
        try:
            with self.repository.transaction() as transaction:
                yield transaction
        except ConstraintViolation as exc:
            if exc.sqlstate == "23505":
                raise ServiceError(409, "already_exists", "Record already exists") from None
            if exc.sqlstate == "23503":
                raise ServiceError(404, "not_found", "Referenced record was not found") from None
            raise ServiceError(422, "invalid_record", "Record violates a data constraint") from None
        except DatabaseUnavailable:
            raise ServiceError(503, "database_unavailable", "Store database is unavailable") from None

    def create_user(self, data: UserCreate) -> User:
        with self.transaction() as tx:
            return User.model_validate(tx.insert("users", {
                "id": str(uuid4()), "email": data.email.casefold(),
                "hash": data.hash.get_secret_value(),
            }))

    def user_by_email(self, email: str) -> GatewayUser:
        with self.transaction() as tx:
            return GatewayUser.model_validate(required(tx.get("users", email=email.casefold()), "User"))

    def profile(self, user_id: UUID) -> StoredProfile:
        with self.transaction() as tx:
            return StoredProfile.model_validate(required(tx.get("profiles", user_id=str(user_id)), "Profile"))

    def put_profile(self, user_id: UUID, data: ProfileUpdate) -> StoredProfile:
        key = str(user_id)
        with self.transaction() as tx:
            required(tx.get("users", id=key, lock=True), "User")
            existing = tx.get("profiles", user_id=key)
            values = data.model_dump(mode="json")
            if existing is None:
                row = tx.insert("profiles", values | {"user_id": key, "profile_version": 1})
            else:
                row = required(tx.update(
                    "profiles", values | {"profile_version": existing["profile_version"] + 1},
                    user_id=key,
                ), "Profile")
            return StoredProfile.model_validate(row)

    def create_idea(self, data: IdeaCreate) -> Idea:
        with self.transaction() as tx:
            return Idea.model_validate(tx.insert("ideas", data.model_dump(mode="json") | {"id": str(uuid4())}))

    def ideas(self, user_id: UUID | None) -> list[Idea]:
        filters = {"user_id": str(user_id)} if user_id is not None else {}
        with self.transaction() as tx:
            return [
                Idea.model_validate(row) for row in tx.select_many("ideas", order=("created_at", "id"), **filters)
            ]

    def idea(self, idea_id: UUID) -> Idea:
        with self.transaction() as tx:
            return Idea.model_validate(required(tx.get("ideas", id=str(idea_id)), "Idea"))

    def create_version(self, idea_id: UUID, data: IdeaVersionCreate) -> IdeaVersion:
        key = str(idea_id)
        with self.transaction() as tx:
            required(tx.get("ideas", id=key, lock=True), "Idea")
            # Serializing on the parent also protects an idea with no versions yet.
            version = tx.last_version(key) + 1
            row = tx.insert("idea_versions", data.model_dump() | {"idea_id": key, "version": version})
            return IdeaVersion.model_validate(row)

    def versions(self, idea_id: UUID) -> list[IdeaVersion]:
        with self.transaction() as tx:
            required(tx.get("ideas", id=str(idea_id)), "Idea")
            return [
                IdeaVersion.model_validate(row)
                for row in tx.select_many("idea_versions", order=("version",), idea_id=str(idea_id))
            ]

    def create_run(self, data: RunCreateRecord) -> StoredRun:
        with self.transaction() as tx:
            row = tx.insert("runs", data.model_dump(mode="json") | {"id": str(data.id or uuid4())})
            return StoredRun.model_validate(row)

    def run(self, run_id: UUID) -> StoredRun:
        with self.transaction() as tx:
            return StoredRun.model_validate(required(tx.get("runs", id=str(run_id)), "Run"))

    def runs(self, user_id: UUID | None) -> list[StoredRun]:
        filters = {"user_id": str(user_id)} if user_id is not None else {}
        with self.transaction() as tx:
            return [
                StoredRun.model_validate(row)
                for row in tx.select_many("runs", order=("created_at", "id"), **filters)
            ]

    def patch_run(self, run_id: UUID, patch: RunUpdate) -> StoredRun:
        with self.transaction() as tx:
            row = tx.update("runs", patch.model_dump(mode="json", exclude_unset=True), id=str(run_id))
            return StoredRun.model_validate(required(row, "Run"))

    def save_verdict(self, verdict: Verdict) -> StoredVerdict:
        try:
            idea_id = str(UUID(verdict.idea_id))
        except ValueError:
            raise ServiceError(422, "invalid_idea_id", "Verdict idea_id must be a UUID") from None
        reference = {"idea_id": idea_id, "version": verdict.version}
        scores = {score.dimension: score for score in verdict.scores}
        if scores.keys() != set(Dimension) or len(verdict.scores) != len(Dimension):
            raise ServiceError(422, "invalid_dimensions", "Provide exactly one score per dimension")
        values = reference | {
            "verdict": verdict.verdict, "score": verdict.score, "confidence": verdict.confidence,
            "stability": verdict.stability, "payload": verdict.model_dump(mode="json"),
        }
        with self.transaction() as tx:
            required(tx.get("idea_versions", lock=True, **reference), "Idea version")
            existing = tx.get("verdicts", idea_id=idea_id, version=verdict.version)
            if existing is None:
                row = tx.insert("verdicts", values | {"id": str(uuid4())})
            else:
                row = required(tx.update("verdicts", values, id=existing["id"]), "Verdict")
            tx.save_dimensions(row["id"], [
                {"verdict_id": row["id"], "dimension": dimension, "score": score.score,
                 "conf": score.confidence, "evidence": score.evidence_ids,
                 "rubric_version": score.rubric_version}
                for dimension, score in scores.items()
            ])
            return StoredVerdict.model_validate(row)

    def verdict(self, idea_id: UUID, version: int) -> StoredVerdict:
        with self.transaction() as tx:
            row = tx.get("verdicts", idea_id=str(idea_id), version=version)
            return StoredVerdict.model_validate(required(row, "Verdict"))

    def compare(self, a: VersionRef, b: VersionRef) -> VerdictComparison:
        with self.transaction() as tx:
            sides = [
                StoredVerdict.model_validate(required(
                    tx.get("verdicts", idea_id=str(ref.idea_id), version=ref.version), "Verdict",
                )).payload
                for ref in (a, b)
            ]
        left, right = ({score.dimension: score.score for score in side.scores} for side in sides)
        return VerdictComparison(a=a, b=b, dimensions=[
            DimensionComparison(dimension=dimension, a=left[dimension], b=right[dimension])
            for dimension in Dimension
        ])

    def create_approval(self, data: ApprovalCreate) -> StoredApproval:
        with self.transaction() as tx:
            return StoredApproval.model_validate(tx.insert(
                "approvals", data.model_dump(mode="json") | {"id": str(uuid4())},
            ))

    def decide_approval(self, approval_id: UUID, data: ApprovalDecision) -> StoredApproval:
        with self.transaction() as tx:
            row = tx.update("approvals", data.model_dump(), id=str(approval_id))
            return StoredApproval.model_validate(required(row, "Approval"))
