"""Scout request, raw record, and manifest contracts."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, StringConstraints

from .sources import Source

Mode = Literal["incremental", "backfill"]
ItemKind = Literal["launch", "complaint", "discussion"]


class ScoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Source
    mode: Mode
    query: Annotated[str, StringConstraints(min_length=1, max_length=100, pattern=r"^[^\x00-\x1f\x7f]+$")] | None = None
    since: AwareDatetime | None = None
    limit: Annotated[int, Field(ge=1, le=360)] = 18
    run_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,100}$")] | None = None


class RawItem(BaseModel):
    source: Source
    external_id: Annotated[str, StringConstraints(min_length=1, max_length=256)]
    url: HttpUrl
    title: str
    text: str
    author_public: str | None = None
    created_at: AwareDatetime | None = None
    score: int | None = None
    comments: int | None = None
    kind: ItemKind


class ScoutResult(BaseModel):
    added_raw: int = 0
    skipped: int = 0
    errors: int = 0
    pages_used: int = 0
    manifest_path: str
    status: Literal["complete", "partial", "failed", "source_disabled", "circuit_open"] = "complete"


class ScoutManifest(ScoutResult):
    source: Source
    mode: Mode
    run_id: str
    since: datetime
    started_at: datetime
    finished_at: datetime
