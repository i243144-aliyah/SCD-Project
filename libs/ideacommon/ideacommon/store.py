"""Internal Store HTTP contracts."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    SecretStr,
    StringConstraints,
    field_validator,
    model_validator,
)

from .schemas import Dimension, Profile, Score, Verdict, Version

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=254,
                                       pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
IdeaSource = Literal["own", "generated"]
RunKind = Literal["validate", "discover", "challenge", "whatif"]
Decision = Literal["approved", "declined"]
CacheKind = Literal["verdict", "retrieval"]


class StoreInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserCreate(StoreInput):
    email: Email
    hash: SecretStr

    @field_validator("hash")
    @classmethod
    def encoded_password_hash(cls, value: SecretStr) -> SecretStr:
        import re

        encoded = value.get_secret_value()
        if not re.fullmatch(
            r"\$(?:2[aby]\$\d{2}\$[./A-Za-z0-9]{53}|"
            r"(?:argon2(?:id|i|d)|scrypt|pbkdf2-sha256)\$[^\s$]+(?:\$[^\s$]+){2,4})",
            encoded,
        ):
            raise ValueError("provide an encoded password hash")
        return value


class User(BaseModel):
    id: UUID
    email: Email
    created_at: datetime


class GatewayUser(User):
    hash: str


class StoredProfile(Profile):
    updated_at: datetime


class IdeaCreate(StoreInput):
    user_id: UUID
    title: Text
    source: IdeaSource
    niche: str | None = None


class Idea(IdeaCreate):
    id: UUID
    created_at: datetime


class IdeaVersionCreate(StoreInput):
    text: Annotated[str, StringConstraints(min_length=1, max_length=5000, pattern=r"\S")]
    change_note: str | None = None


class IdeaVersion(IdeaVersionCreate):
    idea_id: UUID
    version: Version
    created_at: datetime


class RunWrite(StoreInput):
    user_id: UUID
    idea_id: UUID | None = None
    idea_version: Version | None = None
    kind: RunKind
    status: Text = "running"
    state: dict[str, JsonValue] = Field(default_factory=dict)
    result: JsonValue = None

    @model_validator(mode="after")
    def check_version_reference(self) -> Self:
        if self.idea_version is not None and self.idea_id is None:
            raise ValueError("idea_version requires idea_id")
        return self


class RunCreateRecord(RunWrite):
    id: UUID | None = None


class StoredRun(RunWrite):
    id: UUID
    created_at: datetime
    updated_at: datetime


class RunUpdate(StoreInput):
    status: Text | None = None
    state: dict[str, JsonValue] | None = None
    result: JsonValue = None

    @model_validator(mode="after")
    def check_patch(self) -> Self:
        if not self.model_fields_set or any(
            field in self.model_fields_set and getattr(self, field) is None
            for field in ("status", "state")
        ):
            raise ValueError("provide a patch with non-null status or state, or a result")
        return self


class StoredVerdict(BaseModel):
    id: UUID
    payload: Verdict
    created_at: datetime


class ApprovalCreate(StoreInput):
    run_id: UUID
    action: Text
    estimate: dict[str, JsonValue] = Field(default_factory=dict)


class ApprovalDecision(StoreInput):
    decision: Decision


class StoredApproval(ApprovalCreate):
    id: UUID
    decision: Decision | None = None
    decided_at: datetime | None = None


class DimensionComparison(BaseModel):
    dimension: Dimension
    a: Score | None
    b: Score | None


class VersionRef(BaseModel):
    idea_id: UUID
    version: Version


class VerdictComparison(BaseModel):
    a: VersionRef
    b: VersionRef
    dimensions: list[DimensionComparison]


class CacheWrite(StoreInput):
    value: JsonValue
    ttl: Annotated[int, Field(ge=1, le=2_147_483_647)] | None = None


class CacheRead(BaseModel):
    cache_hit: bool
    value: JsonValue = None
