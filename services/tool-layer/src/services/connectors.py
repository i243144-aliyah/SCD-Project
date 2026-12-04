"""Translate validated operations into fixed public API calls."""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated

from ideacommon.errors import ServiceError
from ideacommon.sources import FetchRequest, Source
from pydantic import (
    AliasChoices,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    TypeAdapter,
    ValidationError,
)

Query = Annotated[str, StringConstraints(max_length=256, pattern=r"^[^\x00-\x1f\x7f]*$")]
Limit = Annotated[int, Field(ge=1, le=30)]
Slug = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,40}$")]


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HNItem(Params):
    id: Annotated[int, Field(ge=1, le=2_147_483_647)]


class HNSearch(Params):
    query: Query = ""
    tags: Annotated[str, StringConstraints(pattern=r"^(story|ask_hn|show_hn)$")] = "story"
    hits_per_page: Limit = Field(default=10, validation_alias=AliasChoices("hits_per_page", "hitsPerPage"))
    page: Annotated[int, Field(ge=0, le=100)] = 0
    since: AwareDatetime | None = None


class GitHubSearch(Params):
    q: Query = Field(min_length=1, validation_alias=AliasChoices("q", "query"))
    per_page: Limit = 10
    page: Annotated[int, Field(ge=1, le=100)] = 1


class DevArticles(Params):
    top: Annotated[int, Field(ge=1, le=3650)] | None = None
    tag: Slug | None = None
    per_page: Limit = 10
    page: Annotated[int, Field(ge=1, le=100)] = 1


class RedditPosts(Params):
    subreddit: Slug
    limit: Limit = 10


class ProductPosts(Params):
    first: Limit = 10


@dataclass(frozen=True)
class Call:
    policy: str
    path: str
    params: dict[str, str | int] = field(default_factory=dict)
    payload: dict[str, JsonValue] | None = None
    html: bool = False


PRODUCT_QUERY = (
    "query PublicPosts($first: Int!) { posts(first: $first) { "
    "nodes { id name tagline description url createdAt votesCount commentsCount } } }"
)
DATE = TypeAdapter(AwareDatetime)


def operation(request: FetchRequest) -> tuple[str, Call]:
    name = request.operation.removeprefix(f"{request.source}.")
    key = f"{request.source}.{name}"
    data = request.params
    try:
        match key:
            case "hn.item":
                item = HNItem.model_validate(data)
                return key, Call("hn", f"/item/{item.id}.json")
            case "hn.search_by_date":
                search = HNSearch.model_validate(data)
                return key, Call("hn_algolia", "/search_by_date", {
                    "query": search.query, "tags": search.tags, "hitsPerPage": search.hits_per_page,
                    "page": search.page,
                    **({"numericFilters": f"created_at_i>={int(search.since.timestamp())}"}
                       if search.since is not None else {}),
                })
            case "github.search_repos" | "github.search_issues":
                github = GitHubSearch.model_validate(data)
                path = "/search/repositories" if name == "search_repos" else "/search/issues"
                if re.search(
                    r'[()"\\]|\b(?:OR|NOT)\b|\bvisibility\s*:|\bis\s*:\s*(?:private|internal)|-is:public',
                    github.q, re.IGNORECASE,
                ):
                    raise ServiceError(422, "validation_error", "Search requires a simple public query")
                return key, Call("github", path, github.model_dump() | {"q": github.q + " is:public"})
            case "devto.articles":
                articles = DevArticles.model_validate(data)
                return key, Call("devto", "/articles", articles.model_dump(exclude_none=True))
            case "reddit.new":
                reddit = RedditPosts.model_validate(data)
                return key, Call("reddit", f"/r/{reddit.subreddit}/new", {"limit": reddit.limit, "raw_json": 1})
            case "producthunt.posts":
                product = ProductPosts.model_validate(data)
                return key, Call("producthunt", "/graphql", payload={
                    "query": PRODUCT_QUERY, "variables": {"first": product.first},
                })
    except ValidationError:
        raise ServiceError(422, "validation_error", "Invalid connector parameters") from None
    raise ServiceError(422, "unknown_operation", "Operation is unavailable for this source")


def object_value(value: JsonValue) -> dict[str, JsonValue]:
    return value if isinstance(value, dict) else {}


def array_value(value: JsonValue) -> list[JsonValue]:
    if not isinstance(value, list):
        raise ServiceError(502, "invalid_upstream_response", "Source response has an unexpected shape")
    return value


def field_text(item: dict[str, JsonValue], *fields: str) -> str:
    for name in fields:
        value = item.get(name)
        if isinstance(value, str) and value:
            return value
    return ""


@dataclass(frozen=True)
class PublicRecord:
    name: str
    text: str
    url: str
    external_id: str | None
    created_at: datetime | None
    score: int | None
    comments: int | None


def record_date(item: dict[str, JsonValue]) -> datetime | None:
    for key in ("created_at", "created_at_i", "created_utc", "published_timestamp", "published_at", "createdAt", "time"):
        value = item.get(key)
        if isinstance(value, (str, int, float)) and not isinstance(value, bool):
            try:
                return DATE.validate_python(value)
            except ValidationError:
                continue
    return None


def count(item: dict[str, JsonValue], *fields: str) -> int | None:
    for key in fields:
        value = item.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def normalise(key: str, source: Source, data: JsonValue) -> list[PublicRecord]:
    root = object_value(data)
    if source == "hn":
        raw = [data] if key == "hn.item" else array_value(root.get("hits"))
    elif source == "github":
        raw = array_value(root.get("items"))
    elif source == "devto":
        raw = array_value(data)
    elif source == "reddit":
        raw = [
            object_value(child).get("data")
            for child in array_value(object_value(root.get("data")).get("children"))
        ]
    else:
        if root.get("errors"):
            raise ServiceError(502, "invalid_upstream_response", "Product Hunt returned a GraphQL error")
        raw = array_value(object_value(object_value(root.get("data")).get("posts")).get("nodes"))

    records: list[PublicRecord] = []
    for entry in raw:
        item = object_value(entry)
        if source == "github" and item.get("private") is True:
            continue
        name = field_text(item, "title", "story_title", "name")
        text = field_text(item, "text", "story_text", "comment_text", "description", "body", "selftext", "tagline")
        url = (
            field_text(item, "html_url", "url") if source == "github"
            else field_text(item, "url", "story_url")
        )
        if source == "hn" and not url:
            identifier = str(item.get("objectID", item.get("id", "")))
            if identifier.isascii() and identifier.isdecimal():
                url = f"https://news.ycombinator.com/item?id={identifier}"
        if source == "reddit":
            permalink = field_text(item, "permalink")
            if permalink.startswith("/r/"):
                url = f"https://www.reddit.com{permalink}"
        if name and url:
            native_id = item.get("objectID", item.get("id"))
            records.append(PublicRecord(
                name=name, text=text, url=url,
                external_id=str(native_id) if isinstance(native_id, (str, int)) else None,
                created_at=record_date(item),
                score=count(item, "points", "score", "stargazers_count", "positive_reactions_count", "votesCount"),
                comments=count(item, "num_comments", "comments", "comments_count", "descendants", "commentsCount"),
            ))
    return records
