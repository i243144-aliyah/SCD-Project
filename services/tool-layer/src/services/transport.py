"""Outbound HTTP with hostname constraints, bounded bodies and limited retries."""

import asyncio
import ipaddress
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import ceil
from random import uniform
from urllib.robotparser import RobotFileParser

import httpx
from ideacommon.errors import ServiceError
from prometheus_client import Counter
from pydantic import JsonValue

from ..source_config import SourcePolicy

DOMAIN_REJECTED = Counter("tool_domain_rejected_total", "Disallowed Tool Layer destinations")


def reject_domain() -> ServiceError:
    DOMAIN_REJECTED.inc()
    return ServiceError(403, "domain_rejected", "Destination is outside the source allow-list")


def allowed_url(value: str, policy: SourcePolicy) -> httpx.URL:
    try:
        url = httpx.URL(value)
    except httpx.InvalidURL:
        raise reject_domain() from None
    if (url.scheme != "https" or url.host not in policy.allowed_hosts or url.userinfo
            or url.port not in (None, 443) or url.fragment):
        raise reject_domain()
    try:
        ipaddress.ip_address(url.host)
    except ValueError:
        return url
    raise reject_domain()


def retry_after(value: str | None, now: datetime) -> float:
    if not value:
        return 0
    if value.isascii() and value.isdecimal():
        return float(value) if len(value) <= 8 else 1e8
    try:
        reset = parsedate_to_datetime(value)
        return max(0, (reset.replace(tzinfo=reset.tzinfo or UTC) - now).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return 0


@dataclass
class FetchStats:
    bytes_read: int = 0
    retries: int = 0


@dataclass(frozen=True)
class Payload:
    status: int
    body: bytes
    content_type: str


class Transport:
    def __init__(
        self, client: httpx.AsyncClient, user_agent: str, *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        jitter: Callable[[float, float], float] = uniform,
    ) -> None:
        self.client = client
        self.user_agent = user_agent
        self.sleep = sleep
        self.now = now
        self.jitter = jitter

    async def fetch(
        self, method: str, url: httpx.URL, policy: SourcePolicy, stats: FetchStats, *,
        acquire: Callable[[], Awaitable[None]], first_acquired: bool = False,
        accepted_statuses: frozenset[int] = frozenset(),
        headers: dict[str, str] | None = None,
        params: dict[str, str | int] | None = None,
        json: JsonValue = None,
        data: dict[str, str] | None = None,
        auth: httpx.Auth | None = None,
    ) -> Payload:
        allowed_url(str(url), policy)
        outgoing = {
            "User-Agent": self.user_agent, "Accept": "application/json", "Accept-Encoding": "identity",
        }
        if headers:
            outgoing.update(headers)
        for attempt in range(3):
            if attempt or not first_acquired:
                await acquire()
            try:
                async with asyncio.timeout(policy.timeout_s), self.client.stream(
                    method, url, headers=outgoing, timeout=policy.timeout_s,
                    follow_redirects=False, params=params, json=json, data=data, auth=auth,
                ) as response:
                    status = response.status_code
                    if response.is_success or status in accepted_statuses:
                        if status in accepted_statuses:
                            return Payload(status, b"", "")
                        return await self.read(response, policy.max_page_bytes, stats)
                    if status != 429 and status < 500:
                        raise ServiceError(502, "upstream_failed", "Source rejected the request")
                    retry = retry_after(response.headers.get("Retry-After"), self.now())
            except (httpx.TimeoutException, TimeoutError):
                raise ServiceError(504, "upstream_timeout", "Source request timed out") from None
            except httpx.HTTPError:
                raise ServiceError(502, "upstream_failed", "Source request failed") from None

            if attempt == 2 or retry > 8:
                if status == 429:
                    raise ServiceError(429, "rate_limited", "The source rate limit was reached",
                                       headers={"Retry-After": str(max(1, ceil(retry)))})
                raise ServiceError(502, "upstream_failed", "Source is temporarily unavailable")
            stats.retries += 1
            await self.sleep(max(retry, 0.25 * 2**attempt + self.jitter(0, 0.1)))
        raise AssertionError("retry loop exhausted")

    @staticmethod
    async def read(response: httpx.Response, cap: int, stats: FetchStats) -> Payload:
        encoding = response.headers.get("Content-Encoding", "identity").lower()
        if encoding != "identity":
            raise ServiceError(502, "invalid_upstream_response", "Unexpected response encoding")
        advertised = response.headers.get("Content-Length", "")
        if advertised.isdecimal() and int(advertised) > cap:
            raise ServiceError(502, "upstream_too_large", "Source response exceeds the byte limit")
        content = bytearray()
        # HTTPX preloaded MockTransport responses use the same bounded size check.
        async for chunk in response.aiter_bytes(chunk_size=8192):
            stats.bytes_read += len(chunk)
            if len(content) + len(chunk) > cap:
                raise ServiceError(502, "upstream_too_large", "Source response exceeds the byte limit")
            content.extend(chunk)
        return Payload(response.status_code, bytes(content), response.headers.get("Content-Type", ""))

    async def check_robots(
        self, url: httpx.URL, policy: SourcePolicy, stats: FetchStats,
        acquire: Callable[[], Awaitable[None]],
    ) -> None:
        robots_url = url.copy_with(path="/robots.txt", query=None)
        response = await self.fetch("GET", robots_url, policy, stats, acquire=acquire,
                                    accepted_statuses=frozenset({401, 403, 404}),
                                    headers={"Accept": "text/plain"})
        if response.status == 404:
            return
        parser = RobotFileParser(str(robots_url))
        parser.parse(response.body.decode("utf-8", errors="replace").splitlines())
        if response.status in (401, 403) or not parser.can_fetch(self.user_agent, str(url)):
            raise ServiceError(403, "robots_disallowed", "The source robots policy disallows this page")
