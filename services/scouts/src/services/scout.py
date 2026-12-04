"""Coordinate a source run and write the manifest even on a controlled failure."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from ideacommon.config import Settings
from ideacommon.scouts import ScoutManifest, ScoutRequest, ScoutResult
from ideacommon.sources import Source

from ..repositories.raw import RawStore
from ..sources import devto, github, hn, producthunt, reddit
from .collection import Collection, Tool

PLUGINS: dict[Source, Callable[[Collection], Awaitable[None]]] = {
    "hn": hn.collect, "github": github.collect, "devto": devto.collect,
    "reddit": reddit.collect, "producthunt": producthunt.collect,
}


class Scouts:
    def __init__(
        self, settings: Settings, tool: Tool, *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.settings = settings
        self.tool = tool
        self.store = RawStore(settings.scout_data_dir)
        self.clock = clock
        self.sleep = sleep

    def enabled(self, source: Source) -> bool:
        if source == "reddit":
            return bool(self.settings.reddit_client_id and self.settings.reddit_client_secret)
        if source == "producthunt":
            return bool(self.settings.producthunt_token)
        return True

    async def run(self, request: ScoutRequest) -> ScoutResult:
        start = self.clock()
        window = timedelta(days=30) if request.mode == "backfill" else timedelta(
            hours=6 if request.source == "hn" else 12,
        )
        since = request.since or start - window
        run_id = request.run_id or uuid4().hex
        run = Collection(
            request, run_id, since, start, self.settings, self.store, self.tool,
            clock=self.clock, sleep=self.sleep,
        )
        if not self.enabled(request.source):
            run.result.status = "source_disabled"
        elif await asyncio.to_thread(self.store.circuit_open, request.source, start.timestamp()):
            run.result.status = "circuit_open"
            run.error()
        else:
            await PLUGINS[request.source](run)
            if run.result.errors and run.result.status != "source_disabled":
                run.result.status = "partial" if run.successful_pages else "failed"
        manifest = ScoutManifest(
            **run.result.model_dump(), source=request.source, mode=request.mode, since=since,
            run_id=run_id, started_at=start, finished_at=self.clock(),
        )
        await asyncio.to_thread(self.store.manifest, manifest)
        return run.result
