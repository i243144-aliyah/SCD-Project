"""The Tool Layer wire contracts."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    JsonValue,
    StringConstraints,
)

Source = Literal["hn", "github", "devto", "reddit", "producthunt"]


class FetchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Source
    operation: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_.]{0,47}$")]
    params: Annotated[dict[str, JsonValue], Field(max_length=8)] = Field(default_factory=dict)
    run_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,100}$")]


class SourceItem(BaseModel):
    id: Annotated[str, StringConstraints(pattern=r"^card_[0-9a-f]{8}$")]
    name: str
    text: str
    url: HttpUrl
    source: Source
    external_id: str | None = None
    created_at: AwareDatetime | None = None
    score: int | None = None
    comments: int | None = None


class FetchResult(BaseModel):
    items: list[SourceItem]
    source: Source
    fetched_at: datetime
    cache_hit: bool = False
    sanitiser_flags: list[str] = Field(default_factory=list)


class CardSourceKey(BaseModel):
    external_id: Annotated[str, StringConstraints(min_length=1, max_length=256)]
    url: HttpUrl


class CardSourceLookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Source
    items: Annotated[list[CardSourceKey], Field(max_length=30)]


class KnownCardSources(BaseModel):
    external_ids: list[str]
