"""Public Gateway request and response contracts."""

from typing import Annotated, Literal
from unicodedata import category
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    JsonValue,
    SecretStr,
    StringConstraints,
    field_validator,
)

from .schemas import ProfileUpdate, Verdict


def control_free(value: str) -> str:
    if any(category(char) == "Cc" for char in value):
        raise ValueError("control characters are not allowed")
    return value


Title = Annotated[str, StringConstraints(min_length=1, max_length=200, pattern=r"\S"),
                  AfterValidator(control_free)]
IdeaText = Annotated[str, StringConstraints(min_length=1, max_length=5000, pattern=r"\S"),
                     AfterValidator(control_free)]
Notes = Annotated[str, StringConstraints(max_length=2000), AfterValidator(control_free)]
Skill = Annotated[str, StringConstraints(min_length=1, max_length=100), AfterValidator(control_free)]


class PublicInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


def control_free_input(value: object) -> object:
    return control_free(value) if isinstance(value, str) else value


class Credentials(PublicInput):
    email: Annotated[EmailStr, Field(max_length=254), BeforeValidator(control_free_input)]
    password: Annotated[SecretStr, Field(min_length=10, max_length=256)]

    @field_validator("password")
    @classmethod
    def check_password(cls, value: SecretStr) -> SecretStr:
        control_free(value.get_secret_value())
        return value


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: Literal[3600] = 3600


class ProfileWrite(ProfileUpdate, PublicInput):
    skills: Annotated[list[Skill], Field(max_length=20)]
    hours_per_week: Annotated[float, Field(ge=1, le=80)]
    weeks_available: Annotated[int, Field(ge=1, le=52)]
    team_size: Annotated[int, Field(ge=1, le=6)]
    interests: Annotated[list[Skill], Field(max_length=20)]


class ValidateInput(PublicInput):
    title: Title
    idea_text: IdeaText


class DiscoverInput(PublicInput):
    niche: Title | None = None
    notes: Notes | None = None


class AnswerInput(PublicInput):
    answer: IdeaText


class ApproveInput(PublicInput):
    approval_id: UUID
    decision: Literal["approved", "declined"]


class ChallengeInput(PublicInput):
    objection: Notes
    version: Annotated[int, Field(ge=1)] | None = None


class WhatIfInput(PublicInput):
    change: Notes
    version: Annotated[int, Field(ge=1)] | None = None


class RunAccepted(BaseModel):
    run_id: UUID


class PublicRun(BaseModel):
    run_id: UUID
    status: str
    verdict: Verdict | None = None
    result: JsonValue = None


class GuardDecision(BaseModel):
    allowed: bool
