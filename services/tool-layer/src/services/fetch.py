"""Enforce source policy before access, then normalise and cache public data."""

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from math import ceil
from time import monotonic
from typing import Protocol
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from ideacommon.config import Settings
from ideacommon.errors import ServiceError
from ideacommon.internal_http import InternalHTTP
from ideacommon.metrics import cache_hits_total, cache_misses_total
from ideacommon.sources import (
    CardSourceLookup,
    FetchRequest,
    FetchResult,
    KnownCardSources,
    SourceItem,
)
from ideacommon.tracing import TraceClient
from pydantic import HttpUrl, JsonValue, TypeAdapter, ValidationError
from redis.exceptions import RedisError

from ..source_config import SourcePolicy
from .connectors import Call, normalise, object_value, operation
from .sanitiser import Sanitiser
from .transport import FetchStats, Payload, Transport, allowed_url

JSON = TypeAdapter(JsonValue)
RATE_WAIT = 2.0
REDDIT_TOKEN_URL = "https://www.reddit.com/api/v1/access_token"


class State(Protocol):
    async def reserve_page(self, run_id: str, limit: int) -> bool: ...
    async def rate_delay(self, host: str, rate: int, burst: int) -> float: ...
    async def get(self, key: str) -> str | None: ...
    async def put(self, key: str, value: str, ttl: int) -> None: ...


def canonical_url(value: str) -> HttpUrl | None:
    try:
        url = HttpUrl(value)
        if url.username is not None or url.password is not None:
            return None
        parts = urlsplit(str(url))
        query = urlencode(sorted(
            (name, value) for name, value in parse_qsl(parts.query, keep_blank_values=True)
            if not name.lower().startswith("utm_")
        ))
        return HttpUrl(urlunsplit(parts._replace(query=query, fragment="")))
    except (ValidationError, ValueError):
        return None


def decode(payload: Payload) -> JsonValue:
    if "text/html" in payload.content_type.lower():
        raise ServiceError(502, "invalid_upstream_response", "Unexpected HTML from source API")
    try:
        return JSON.validate_json(payload.body)
    except ValidationError:
        raise ServiceError(502, "invalid_upstream_response", "Source returned malformed JSON") from None


class FetchService:
    def __init__(
        self, settings: Settings, sources: dict[str, SourcePolicy], state: State,
        transport: Transport, sanitiser: Sanitiser, *,
        clock: Callable[[], float] = monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.settings = settings
        self.sources = sources
        self.state = state
        self.transport = transport
        self.sanitiser = sanitiser
        self.clock = clock
        self.sleep = sleep
        self.reddit_lock = asyncio.Lock()
        self.reddit_token: tuple[str, float] | None = None

    async def acquire(self, host: str, policy: SourcePolicy) -> None:
        rate = policy.rate_limit_per_min
        if host == "api.github.com" and self.settings.github_token:
            rate = policy.authenticated_rate_limit_per_min or rate
        deadline = self.clock() + RATE_WAIT
        while delay := await self.state.rate_delay(host, rate, policy.burst):
            if self.clock() + delay > deadline:
                raise ServiceError(429, "rate_limited", "Source rate limit reached",
                                   headers={"Retry-After": str(max(1, ceil(delay)))})
            await self.sleep(delay)

    def enabled(self, call: Call, policy: SourcePolicy) -> bool:
        if not policy.enabled:
            return False
        if call.policy == "reddit":
            return bool(self.settings.reddit_client_id and self.settings.reddit_client_secret)
        if call.policy == "producthunt":
            return bool(self.settings.producthunt_token)
        return not policy.requires_key or (call.policy == "github" and bool(self.settings.github_token))

    async def headers(self, call: Call, policy: SourcePolicy, stats: FetchStats) -> dict[str, str]:
        if call.policy == "github":
            headers = {"Accept": "application/vnd.github+json"}
            if self.settings.github_token:
                headers["Authorization"] = f"Bearer {self.settings.github_token.get_secret_value()}"
            return headers
        if call.policy == "producthunt" and self.settings.producthunt_token:
            return {"Authorization": f"Bearer {self.settings.producthunt_token.get_secret_value()}"}
        if call.policy == "reddit":
            return {"Authorization": f"Bearer {await self.reddit_auth(policy, stats)}"}
        return {}

    async def reddit_auth(self, policy: SourcePolicy, stats: FetchStats) -> str:
        async with self.reddit_lock:
            if self.reddit_token and self.reddit_token[1] > self.clock():
                return self.reddit_token[0]
            client_id = self.settings.reddit_client_id
            secret = self.settings.reddit_client_secret
            if not client_id or secret is None:
                raise ServiceError(403, "source_disabled", "Source credentials are unavailable")
            endpoint = allowed_url(REDDIT_TOKEN_URL, policy)
            payload = await self.transport.fetch(
                "POST", endpoint, policy, stats, acquire=lambda: self.acquire(endpoint.host, policy),
                auth=httpx.BasicAuth(client_id, secret.get_secret_value()),
                data={"grant_type": "client_credentials"},
            )
            token = object_value(decode(payload))
            value, lifetime = token.get("access_token"), token.get("expires_in")
            if not isinstance(value, str) or not isinstance(lifetime, int) or lifetime < 1:
                raise ServiceError(502, "invalid_upstream_response", "Invalid Reddit token response")
            self.reddit_token = value, self.clock() + max(0, lifetime - 30)
            return value

    async def known_cards(self, request: FetchRequest) -> KnownCardSources:
        from uuid import uuid4

        try:
            lookup = CardSourceLookup.model_validate({**request.params, "source": request.source})
        except ValidationError:
            raise ServiceError(422, "validation_error", "Invalid card lookup parameters") from None
        service = InternalHTTP("kb", self.settings.kb_url, self.transport.client)
        async with (
            TraceClient(settings=self.settings) as traces,
            traces.trace_step(request.run_id, "tool-layer", "tool_call", tool="known_cards",
                              step_id=(uuid4().int % 2**31) + 1),
        ):
            response = await service.request(
                "POST", "/card-sources/known", json=lookup.model_dump(mode="json"),
            )
            return service.parse(response, TypeAdapter(KnownCardSources))

    async def fetch(self, request: FetchRequest) -> FetchResult:
        stats = FetchStats()
        # Unique steps allow multiple parallel fetch calls in the same run.
        from uuid import uuid4

        async with (
            TraceClient(settings=self.settings) as traces,
            traces.trace_step(request.run_id, "tool-layer", "tool_call",
                              step_id=(uuid4().int % 2**31) + 1, tool="fetch",
                              input={"source": request.source, "operation": request.operation}) as trace,
        ):
            try:
                result = await self.process(request, stats)
                trace.cache_hit = result.cache_hit
                return result
            except RedisError:
                raise ServiceError(503, "redis_unavailable", "Tool Layer controls are unavailable") from None
            finally:
                trace.retries = stats.retries
                trace.output = {"bytes": stats.bytes_read}

    async def process(self, request: FetchRequest, stats: FetchStats) -> FetchResult:
        key, call = operation(request)
        policy = self.sources[call.policy]
        if not self.enabled(call, policy):
            raise ServiceError(403, "source_disabled", "Source is disabled")
        base = allowed_url(policy.base_url, policy)
        if base.query:
            from .transport import reject_domain

            raise reject_domain()
        url = allowed_url(str(base).rstrip("/") + call.path, policy)
        if not await self.state.reserve_page(request.run_id, self.settings.tools_max_pages):
            raise ServiceError(402, "budget_exceeded", "Run page budget exceeded", {
                "estimate": {"pages": 1}, "max_pages": self.settings.tools_max_pages,
            })

        async def acquire() -> None:
            await self.acquire(url.host, policy)

        await acquire()
        encoded = json.dumps([3, key, call.params, call.payload], sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(encoded.encode()).hexdigest()
        cached = await self.state.get(digest)
        if cached is not None:
            cache_hits_total.inc()
            return FetchResult.model_validate_json(cached).model_copy(update={"cache_hit": True})
        cache_misses_total.inc()
        if call.html:
            await self.transport.check_robots(url, policy, stats, acquire)
        headers = await self.headers(call, policy, stats)
        payload = await self.transport.fetch(
            "POST" if call.payload else "GET", url, policy, stats, acquire=acquire, first_acquired=True,
            params=call.params, json=call.payload, headers=headers,
        )
        items, flags = [], set[str]()
        for record in normalise(key, request.source, decode(payload)):
            url_out = canonical_url(record.url)
            if not url_out:
                continue
            name, name_flags = self.sanitiser.clean(record.name, 240)
            text, text_flags = self.sanitiser.clean(record.text, 5000)
            if not name:
                continue
            flags.update(name_flags | text_flags)
            card = hashlib.sha1(str(url_out).encode(), usedforsecurity=False).hexdigest()[:8]
            items.append(SourceItem(
                id=f"card_{card}", name=name, text=text, url=url_out, source=request.source,
                external_id=record.external_id, created_at=record.created_at,
                score=record.score, comments=record.comments,
            ))
        result = FetchResult(items=items, source=request.source, fetched_at=datetime.now(UTC),
                             sanitiser_flags=sorted(flags))
        await self.state.put(digest, result.model_dump_json(), policy.cache_ttl_s)
        return result
