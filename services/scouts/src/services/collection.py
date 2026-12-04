"""Per-run budget and page processing shared by source plugins."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Protocol

from ideacommon.config import Settings
from ideacommon.errors import ServiceError
from ideacommon.scouts import ItemKind, RawItem, ScoutRequest, ScoutResult
from ideacommon.sources import FetchRequest, FetchResult, KnownCardSources, SourceItem
from prometheus_client import Counter
from pydantic import JsonValue

from ..repositories.raw import RawStore

PAGES = Counter("scout_pages_total", "Scout attempts to fetch a source page", ["source"])
BREAKER = Counter("scout_circuit_open_total", "Scout circuit breaker transitions", ["source"])


class Tool(Protocol):
    async def fetch(self, payload: FetchRequest) -> FetchResult: ...
    async def known(self, payload: FetchRequest) -> KnownCardSources: ...


def raw_item(item: SourceItem, kind: ItemKind) -> RawItem:
    return RawItem(
        source=item.source, external_id=item.external_id or item.id, url=item.url,
        title=item.name, text=item.text, created_at=item.created_at, score=item.score,
        comments=item.comments, kind=kind,
    )


class Collection:
    def __init__(
        self, request: ScoutRequest, run_id: str, since: datetime, started: datetime,
        settings: Settings, store: RawStore, tool: Tool, *,
        clock: Callable[[], datetime], sleep: Callable[[float], Awaitable[None]],
    ) -> None:
        self.request = request
        self.run_id = run_id
        self.since = since
        self.started = started
        self.settings = settings
        self.store = store
        self.tool = tool
        self.clock = clock
        self.sleep = sleep
        self.result = ScoutResult(manifest_path=str(store.manifests))
        self.halted = False
        self.successful_pages = 0

    @property
    def ready(self) -> bool:
        return not self.halted and self.result.pages_used < self.settings.scout_max_pages and self.remaining > 0

    @property
    def remaining(self) -> int:
        return max(0, self.request.limit - self.result.added_raw)

    def error(self) -> None:
        self.result.errors += 1

    async def update_circuit(self, successful: bool) -> None:
        opened = await asyncio.to_thread(
            self.store.record_attempt, self.request.source, successful, self.settings.scout_failure_threshold,
            self.clock().timestamp(), self.settings.scout_circuit_cooldown_s,
        )
        if opened:
            BREAKER.labels(self.request.source).inc()
            self.halted = True

    async def fetch(self, operation: str, params: dict[str, JsonValue]) -> FetchResult | None:
        request = FetchRequest(source=self.request.source, operation=operation, params=params, run_id=self.run_id)
        for attempt in range(3):
            if not self.ready:
                break
            self.result.pages_used += 1
            PAGES.labels(self.request.source).inc()
            try:
                result = await self.tool.fetch(request)
                if result.source != self.request.source or any(item.source != result.source for item in result.items):
                    raise ServiceError(502, "invalid_tool_response", "Mismatched source response")
                return result
            except ServiceError as error:
                if error.body.code == "source_disabled":
                    self.halted = True
                    self.result.status = "source_disabled"
                    return None
                if error.status_code == 402:
                    self.halted = True
                    break
                if (error.status_code != 429 and error.status_code < 500) or attempt == 2 or not self.ready:
                    break
                header = (error.headers or {}).get("Retry-After", "")
                delay = int(header) if header.isascii() and header.isdecimal() and len(header) <= 6 else 0
                if delay > 10:
                    break
                await self.sleep(max(delay, 0.5 * 2**attempt))
        self.error()
        if not self.halted:
            await self.update_circuit(False)
        return None

    async def page(
        self, operation: str, params: dict[str, JsonValue], kind: ItemKind,
    ) -> list[SourceItem] | None:
        if not self.ready:
            return None
        result = await self.fetch(operation, params)
        if result is None:
            return None
        cutoff = [item for item in result.items if item.created_at is None or item.created_at >= self.since]
        self.result.skipped += len(result.items) - len(cutoff)
        ids, urls = await asyncio.to_thread(self.store.snapshot, self.request.source)
        fresh = []
        for item in cutoff:
            raw = raw_item(item, kind)
            if raw.external_id in ids or str(raw.url) in urls:
                self.result.skipped += 1
                continue
            ids.add(raw.external_id)
            urls.add(str(raw.url))
            fresh.append(raw)
        if fresh:
            lookup = FetchRequest(
                source=self.request.source, operation="known_cards", run_id=self.run_id,
                params={"items": [{"external_id": item.external_id, "url": str(item.url)} for item in fresh]},
            )
            try:
                existing = set((await self.tool.known(lookup)).external_ids)
            except ServiceError:
                self.error()
                await self.update_circuit(False)
                return None
            self.result.skipped += sum(item.external_id in existing for item in fresh)
            unseen = [item for item in fresh if item.external_id not in existing][:self.remaining]
            added, skipped = await asyncio.to_thread(
                self.store.append, self.request.source, self.started.date(), unseen,
            )
            self.result.added_raw += added
            self.result.skipped += skipped
        self.successful_pages += 1
        await self.update_circuit(True)
        return result.items
