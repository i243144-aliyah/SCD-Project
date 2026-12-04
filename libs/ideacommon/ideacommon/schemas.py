"""JSON contracts shared by the services."""

from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    JsonValue,
    StringConstraints,
    model_validator,
)

Score = Annotated[float, Field(ge=0, le=5)]
Confidence = Annotated[float, Field(ge=0, le=1)]
Percent = Annotated[float, Field(ge=0, le=100)]
Nonnegative = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Count = Annotated[int, Field(ge=0)]
Version = Annotated[int, Field(ge=1)]
CardId = Annotated[str, StringConstraints(pattern=r"^card_[0-9a-f]{8}$")]
EvidenceId = Annotated[str, StringConstraints(pattern=r"^card_[0-9a-f]{8}#c\d+$")]
GateName = Literal["evidence", "feasibility", "risk", "duplicate"]
GateStatus = Literal["pass", "fail", "not_run"]
TraceKind = Literal["agent_step", "tool_call", "llm_call", "decision"]
EventType = Literal[
    "run_started", "agent_started", "tool_call", "llm_call", "cost_update", "question",
    "approval_required", "score", "verdict", "objection", "done", "error",
]


def utc_now() -> datetime:
    return datetime.now(UTC)


class Dimension(StrEnum):
    DEMAND_PAIN = "demand_pain"
    COMPETITION = "competition"
    DIFFERENTIATION = "differentiation"
    FEASIBILITY = "feasibility"
    RISK = "risk"
    LEARNING = "learning"


class VerdictLabel(StrEnum):
    GO = "GO"
    PIVOT = "PIVOT"
    NO_GO = "NO-GO"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class Stability(StrEnum):
    STABLE = "STABLE"
    BORDERLINE = "BORDERLINE"


class Goal(StrEnum):
    STARTUP = "startup"
    PORTFOLIO = "portfolio"
    COURSE_PROJECT = "course_project"


class Compute(StrEnum):
    LAPTOP = "laptop"
    FREE_GPU = "free_gpu"
    PAID = "paid"


class IdeaCard(BaseModel):
    id: CardId
    name: str
    summary: str
    problem: str
    customer: str
    niche_tags: list[str]
    stage: str
    funding_usd: Nonnegative | None = None
    source: str
    url: HttpUrl
    published_at: date | None = None
    fetched_at: date
    text: str


class ProfileUpdate(BaseModel):
    skills: list[str]
    hours_per_week: Nonnegative
    weeks_available: Count
    team_size: Annotated[int, Field(ge=1)]
    compute: Compute
    goal: Goal
    interests: list[str]


class Profile(ProfileUpdate):
    user_id: str
    profile_version: Version = 1


class EvidenceItem(BaseModel):
    evidence_id: EvidenceId
    card_id: CardId
    quote: str
    source: str
    url: HttpUrl
    retrieved_at: datetime

    @model_validator(mode="after")
    def match_card_id(self) -> "EvidenceItem":
        if self.evidence_id.split("#", 1)[0] != self.card_id:
            raise ValueError("evidence_id must refer to card_id")
        return self


class DimensionScore(BaseModel):
    dimension: Dimension
    score: Score | None
    confidence: Confidence
    evidence_ids: list[EvidenceId]
    features: dict[str, JsonValue]
    reason: str
    rubric_version: str
    model: str
    abstained: bool = False
    extras: dict[str, JsonValue] = Field(default_factory=dict)


class Gates(BaseModel):
    evidence: GateStatus = "not_run"
    feasibility: GateStatus = "not_run"
    risk: GateStatus = "not_run"
    duplicate: GateStatus = "not_run"


class Weights(BaseModel):
    demand_pain: Percent
    competition: Percent
    differentiation: Percent
    feasibility: Percent
    risk: Percent
    learning: Percent

    @model_validator(mode="after")
    def check_sum(self) -> "Weights":
        if abs(sum(self.model_dump().values()) - 100) > 1e-9:
            raise ValueError("weights must sum to 100")
        return self


class Thresholds(BaseModel):
    T_go: Percent = 70
    T_no: Percent = 50
    floor: Score = 1.5

    @model_validator(mode="after")
    def check_order(self) -> "Thresholds":
        if self.T_no > self.T_go:
            raise ValueError("T_no must not exceed T_go")
        return self


class GoChange(BaseModel):
    change: str
    dimension: Dimension | None = None
    delta: Nonnegative | None = None
    new_score: Percent | None = None
    new_verdict: VerdictLabel | None = None
    stable_after: bool | None = None


class SensitivityFlip(BaseModel):
    dimension: Dimension
    adjustment: float
    verdict: VerdictLabel
    kind: Literal["weight", "score"]


class Sensitivity(BaseModel):
    runs: Count
    flipped: Count
    flips: list[SensitivityFlip] = Field(default_factory=list)


class VerdictVersions(BaseModel):
    engine_version: str
    rubric_set_version: str
    profile_version: Version
    config_hash: str


class Verdict(BaseModel):
    idea_id: str
    version: Version
    run_id: str
    verdict: VerdictLabel
    stability: Stability | None = None
    score: Percent | None = None
    confidence: Confidence | None = None
    gates: Gates
    weights: Weights
    thresholds: Thresholds
    scores: list[DimensionScore]
    weakest_dimension: Dimension | None = None
    what_would_make_go: list[GoChange] = Field(default_factory=list)
    sensitivity: Sensitivity | None = None
    versions: VerdictVersions
    failed_gate: GateName | None = None
    missing: list[Dimension] = Field(default_factory=list)
    hours_gap: Nonnegative | None = None
    blockers: list[str] = Field(default_factory=list)
    duplicate_product: str | None = None
    gate_details: dict[str, JsonValue] = Field(default_factory=dict)


class TraceRecord(BaseModel):
    run_id: str
    step_id: Version
    parent_step: Version | None = None
    agent: str
    kind: TraceKind
    tool: str | None = None
    input: JsonValue = None
    output: JsonValue = None
    tokens_in: Count = 0
    tokens_out: Count = 0
    cost_usd: Nonnegative = 0
    latency_ms: Nonnegative = 0
    retries: Count = 0
    model: str | None = None
    cache_hit: bool = False
    error: str | None = None
    ts: datetime = Field(default_factory=utc_now)


class RunEvent(BaseModel):
    run_id: str
    type: EventType
    data: dict[str, JsonValue] = Field(default_factory=dict)
    ts: datetime = Field(default_factory=utc_now)


class ValidateRequest(BaseModel):
    idea_text: Annotated[str, StringConstraints(max_length=5000, pattern=r"\S")]
    profile: Profile


class RunCreate(BaseModel):
    kind: Literal["validate", "discover"]
    profile: Profile
    run_id: UUID | None = None
    idea_id: UUID | None = None
    idea_version: Version | None = None
    idea_text: Annotated[str, StringConstraints(max_length=5000, pattern=r"\S")] | None = None
    niche: Annotated[str, StringConstraints(max_length=200)] | None = None
    notes: Annotated[str, StringConstraints(max_length=2000)] | None = None

    @model_validator(mode="after")
    def check_kind(self) -> "RunCreate":
        if self.kind == "validate" and self.idea_text is None:
            raise ValueError("validation requires idea_text")
        if self.kind == "validate" and self.run_id is not None and (
            self.idea_id is None or self.idea_version is None
        ):
            raise ValueError("a persisted validation run requires an idea version")
        return self


class RunState(BaseModel):
    run_id: UUID
    status: Literal["running", "done", "error"]
    verdict: Verdict | None = None


class VerdictScore(DimensionScore):
    features: dict[str, JsonValue] = Field(default_factory=dict)
    reason: str = ""
    rubric_version: str = ""
    model: str = ""


class DuplicateInput(BaseModel):
    flag: bool
    product: str | None = None


class GateInputs(BaseModel):
    n_sources: Count
    n_platforms: Count
    estimated_hours: Nonnegative
    available_hours: Nonnegative
    blockers: list[str]
    duplicate: DuplicateInput


class AcceptedObjection(BaseModel):
    dimension: Dimension
    objection_id: Annotated[str, StringConstraints(min_length=1)]


class VerdictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    goal: Goal | None = None
    weights: Weights | None = None
    scores: Annotated[list[VerdictScore], Field(min_length=6, max_length=6)]
    gate_inputs: GateInputs
    accepted_objections: list[AcceptedObjection] = Field(default_factory=list)
    profile_version: Version
    rubric_set_version: str
    idea_id: str
    version: Version
    run_id: Annotated[str, StringConstraints(min_length=1)]

    @model_validator(mode="after")
    def check_inputs(self) -> "VerdictRequest":
        if (self.goal is None) == (self.weights is None):
            raise ValueError("provide exactly one of goal or weights")
        if {score.dimension for score in self.scores} != set(Dimension):
            raise ValueError("provide one score per dimension")
        if any(score.score is None and not score.abstained for score in self.scores):
            raise ValueError("a null score must be marked abstained")
        if len({item.objection_id for item in self.accepted_objections}) != len(
            self.accepted_objections,
        ):
            raise ValueError("objection IDs must be unique")
        return self


class ApprovalRequest(BaseModel):
    run_id: str
    action: str
    reason: str
    estimated_tokens: Count = 0
    estimated_pages: Count = 0
    estimated_steps: Count = 0
    estimated_cost_usd: Nonnegative = 0


class Claim(BaseModel):
    id: str
    text: str
    evidence_ids: Annotated[list[EvidenceId], Field(min_length=1)]


class ClaimCheckResult(BaseModel):
    claim_id: str
    supported: bool
    reason: str


class Objection(BaseModel):
    dimension: Dimension
    reason: str
    evidence_ids: list[EvidenceId]
    severity: str
    accepted: bool = False
