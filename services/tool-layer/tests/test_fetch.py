import json
from dataclasses import dataclass, field
from importlib import import_module
from typing import Any

import httpx
import pytest
import respx
from ideacommon.config import Settings
from ideacommon.errors import ServiceError
from ideacommon.sources import FetchRequest, Source
from pydantic import SecretStr

FetchService = import_module("services.tool-layer.src.services.fetch").FetchService
Sanitiser = import_module("services.tool-layer.src.services.sanitiser").Sanitiser
transport = import_module("services.tool-layer.src.services.transport")
FetchStats, Transport, allowed_url = transport.FetchStats, transport.Transport, transport.allowed_url
config = import_module("services.tool-layer.src.source_config")
load_patterns, load_sources = config.load_patterns, config.load_sources


@dataclass
class Memory:
    pages: dict[str, int] = field(default_factory=dict)
    cache: dict[str, tuple[str, int]] = field(default_factory=dict)
    delays: list[float] = field(default_factory=list)
    rates: list[tuple[str, int, int]] = field(default_factory=list)

    async def reserve_page(self, run_id: str, limit: int) -> bool:
        used = self.pages.get(run_id, 0)
        if used >= limit:
            return False
        self.pages[run_id] = used + 1
        return True

    async def rate_delay(self, host: str, rate: int, burst: int) -> float:
        self.rates.append((host, rate, burst))
        return self.delays.pop(0) if self.delays else 0

    async def get(self, key: str) -> str | None:
        return self.cache[key][0] if key in self.cache else None

    async def put(self, key: str, value: str, ttl: int) -> None:
        self.cache[key] = value, ttl


class Clock:
    def __init__(self) -> None:
        self.elapsed = 0.0
        self.waits: list[float] = []

    def now(self) -> float:
        return self.elapsed

    async def sleep(self, amount: float) -> None:
        self.waits.append(amount)
        self.elapsed += amount


@dataclass(frozen=True)
class Example:
    source: Source
    operation: str
    address: str
    method: str
    params: dict[str, Any]
    response: Any


URL = "https://example.org/post"
EXAMPLES = [
    Example("hn", "item", "https://hacker-news.firebaseio.com/v0/item/8863.json", "GET",
            {"id": 8863}, {"id": 8863, "title": "Example", "url": URL}),
    Example("hn", "search_by_date", "https://hn.algolia.com/api/v1/search_by_date", "GET",
            {"query": "python"}, {"hits": [{"objectID": "10", "title": "Example", "url": URL}]}),
    Example("github", "search_repos", "https://api.github.com/search/repositories", "GET",
            {"q": "python"}, {"items": [{"name": "Example", "description": "Public", "html_url": URL}]}),
    Example("github", "search_issues", "https://api.github.com/search/issues", "GET",
            {"q": "python"}, {"items": [{"title": "Example", "body": "Public", "html_url": URL}]}),
    Example("devto", "articles", "https://dev.to/api/articles", "GET",
            {"tag": "python"}, [{"title": "Example", "description": "Public", "url": URL}]),
    Example("reddit", "new", "https://oauth.reddit.com/r/programming/new", "GET",
            {"subreddit": "programming"}, {"data": {"children": [{"data": {
                "title": "Example", "selftext": "Public", "permalink": "/r/programming/comments/abc/example/",
            }}]}}),
    Example("producthunt", "posts", "https://api.producthunt.com/v2/api/graphql", "POST",
            {"first": 2}, {"data": {"posts": {"nodes": [{"name": "Example", "tagline": "Public", "url": URL}]}}}),
]


def service(http: httpx.AsyncClient, memory: Memory, clock: Clock, settings: Settings) -> Any:
    return FetchService(settings, load_sources(), memory, Transport(
        http, "IdeaValidator test", sleep=clock.sleep, jitter=lambda _a, _b: 0,
    ), Sanitiser(load_patterns()), clock=clock.now, sleep=clock.sleep)


def credentials() -> Settings:
    return Settings(  # type: ignore[call-arg]
        reddit_client_id="test-client", reddit_client_secret=SecretStr("test-secret"),
        producthunt_token=SecretStr("test-producthunt"), github_token=SecretStr("test-github"),
        agentops_url=None, _env_file=None,
    )


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("example", EXAMPLES, ids=lambda item: f"{item.source}.{item.operation}")
@pytest.mark.parametrize("scenario", ["success", "429", "5xx", "timeout", "malformed", "oversize"])
async def test_connectors(example: Example, scenario: str) -> None:
    clock, memory = Clock(), Memory()
    if example.source == "reddit":
        respx.post("https://www.reddit.com/api/v1/access_token").respond(
            200, json={"access_token": "test-reddit", "expires_in": 3600},
        )
    route = respx.route(method=example.method, scheme="https",
                        host=httpx.URL(example.address).host, path=httpx.URL(example.address).path)
    expected_error = None
    match scenario:
        case "success":
            route.respond(200, json=example.response)
        case "429":
            route.side_effect = [httpx.Response(429, headers={"Retry-After": "1"}),
                                 httpx.Response(200, json=example.response)]
        case "5xx":
            route.side_effect = [httpx.Response(503), httpx.Response(500), httpx.Response(200, json=example.response)]
        case "timeout":
            route.mock(side_effect=httpx.ReadTimeout("mock"))
            expected_error = "upstream_timeout"
        case "malformed":
            route.respond(200, text="invalid JSON")
            expected_error = "invalid_upstream_response"
        case "oversize":
            route.respond(200, content=b"x" * 600)
            expected_error = "upstream_too_large"
    async with httpx.AsyncClient() as http:
        fetcher = service(http, memory, clock, credentials())
        if scenario == "oversize":
            for policy in fetcher.sources.values():
                policy.max_page_bytes = 512
        request = FetchRequest(source=example.source, operation=example.operation,
                               params=example.params, run_id="run_fixture")
        if expected_error:
            with pytest.raises(ServiceError) as error:
                await fetcher.fetch(request)
            assert error.value.body.code == expected_error
        else:
            result = await fetcher.fetch(request)
            assert len(result.items) == 1 and result.items[0].name == "Example"
            assert result.items[0].source == example.source
            assert result.items[0].id.startswith("card_")
    assert clock.waits == {"429": [1.0], "5xx": [0.25, 0.5]}.get(scenario, [])
    if scenario in {"429", "5xx"}:
        assert route.call_count == len(clock.waits) + 1
    if example.source in {"github", "reddit", "producthunt"}:
        assert route.calls.last.request.headers["Authorization"] == f"Bearer test-{example.source}"


@pytest.mark.asyncio
@respx.mock
async def test_caps_cache_allowlist_trace_and_disabled() -> None:
    clock, memory = Clock(), Memory(delays=[0.75, 0.0, 0.0])
    settings = Settings(tools_max_pages=2, agentops_url="http://agentops.test", _env_file=None)  # type: ignore[call-arg]
    trace = respx.post("http://agentops.test/trace").respond(204)
    upstream = respx.get("https://hacker-news.firebaseio.com/v0/item/8863.json").respond(
        200, json={"id": 8863, "title": "Example", "url": URL},
    )
    request = FetchRequest(source="hn", operation="hn.item", params={"id": 8863}, run_id="run_api")
    async with httpx.AsyncClient() as http:
        fetcher = service(http, memory, clock, settings)
        first = await fetcher.fetch(request)
        assert not first.cache_hit
        assert json.loads(trace.calls.last.request.content)[0]["output"]["bytes"] > 0
        second = await fetcher.fetch(request)
        assert second.cache_hit and first.fetched_at == second.fetched_at and upstream.call_count == 1
        assert json.loads(trace.calls.last.request.content)[0]["cache_hit"] is True
        assert next(iter(memory.cache.values()))[1] == 900
        with pytest.raises(ServiceError) as error:
            await fetcher.fetch(request)
        assert error.value.status_code == 402
        assert error.value.body.details["estimate"] == {"pages": 1}
        assert clock.waits == [0.75]
        for source, operation, params in (("reddit", "new", {"subreddit": "python"}),
                                           ("producthunt", "posts", {})):
            disabled = FetchRequest.model_validate({
                "source": source, "operation": operation, "params": params, "run_id": "other",
            })
            with pytest.raises(ServiceError) as error:
                await fetcher.fetch(disabled)
            assert error.value.body.code == "source_disabled"
        memory.delays = [3]
        with pytest.raises(ServiceError) as error:
            await fetcher.fetch(request.model_copy(update={"run_id": "run_limited"}))
        assert error.value.status_code == 429 and error.value.headers == {"Retry-After": "3"}
        fetcher.sources["hn"].base_url = "https://hacker-news.firebaseio.com.evil.test/v0"
        with pytest.raises(ServiceError) as error:
            await fetcher.fetch(request.model_copy(update={"run_id": "run_rejected"}))
        assert error.value.body.code == "domain_rejected" and "run_rejected" not in memory.pages
        assert upstream.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_robots_disallow() -> None:
    respx.get("https://dev.to/robots.txt").respond(200, text="User-agent: *\nDisallow: /private\n")
    policy = load_sources()["devto"]
    async with httpx.AsyncClient() as http:
        tool = Transport(http, "IdeaValidator test")

        async def acquire() -> None:
            return

        with pytest.raises(ServiceError) as error:
            await tool.check_robots(allowed_url("https://dev.to/private/page", policy),
                                    policy, FetchStats(), acquire)
        assert error.value.body.code == "robots_disallowed"


@pytest.mark.asyncio
@respx.mock
async def test_github_scope_and_redirects() -> None:
    state, clock = Memory(), Clock()
    route = respx.get("https://api.github.com/search/repositories").respond(200, json={
        "items": [
            {"name": "Public", "html_url": URL, "private": False},
            {"name": "Private", "html_url": "https://example.org/private", "private": True},
        ],
    })
    async with httpx.AsyncClient(follow_redirects=True) as client:
        fetcher = service(client, state, clock, credentials())
        request = FetchRequest(source="github", operation="search_repos", params={"q": "python"},
                               run_id="public_search")
        result = await fetcher.fetch(request)
        assert [item.name for item in result.items] == ["Public"]
        assert route.calls.last.request.url.params["q"] == "python is:public"
        with pytest.raises(ServiceError) as error:
            await fetcher.fetch(request.model_copy(update={"params": {"q": "python IS:PRIVATE"}}))
        assert error.value.status_code == 422 and route.call_count == 1
        route.respond(302, headers={"Location": "https://unexpected.example/"})
        with pytest.raises(ServiceError) as error:
            await fetcher.fetch(request.model_copy(update={"params": {"q": "rust"}}))
        assert error.value.body.code == "upstream_failed" and route.call_count == 2
