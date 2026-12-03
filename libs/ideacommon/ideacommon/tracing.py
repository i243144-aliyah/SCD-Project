"""Batch trace delivery with bounded in-memory buffering."""

import asyncio
import logging
from collections import deque
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from itertools import count, islice
from time import perf_counter
from types import TracebackType
from typing import Self

import httpx
from pydantic import JsonValue

from .config import Settings, load_settings
from .logging import run_id_var
from .schemas import TraceKind, TraceRecord

logger = logging.getLogger(__name__)
_step_ids = count(1)


class TraceClient:
    """Use as an async context manager or flush at run boundaries."""

    def __init__(
        self, agentops_url: str | None = None, *, batch_size: int = 25,
        http: httpx.AsyncClient | None = None, settings: Settings | None = None,
    ) -> None:
        base_url = agentops_url
        if base_url is None:
            base_url = (settings or load_settings()).agentops_url
        self.url = f"{base_url.rstrip('/')}/trace" if base_url else None
        self.batch_size = min(max(batch_size, 1), 1000)
        self._http = http if http is not None else httpx.AsyncClient(timeout=3.0)
        self._owns_http = http is None
        self._pending: deque[TraceRecord] = deque(maxlen=1000)
        self._flush_lock = asyncio.Lock()

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    async def record(self, record: TraceRecord) -> None:
        if len(self._pending) == self._pending.maxlen:
            logger.warning("Trace buffer full. Dropping oldest record.")
        self._pending.append(record)
        if len(self._pending) >= self.batch_size and not self._flush_lock.locked():
            await self.flush()

    async def flush(self) -> None:
        if self.url is None:
            return
        try:
            async with self._flush_lock:
                # Detach each batch before awaiting I/O so concurrent producers can append.
                while self._pending:
                    batch = list(islice(self._pending, self.batch_size))
                    for _ in batch:
                        self._pending.popleft()
                    delivered = False
                    try:
                        response = await self._http.post(
                            self.url, json=[item.model_dump(mode="json") for item in batch],
                        )
                        response.raise_for_status()
                        delivered = True
                    finally:
                        if not delivered:
                            available = 1000 - len(self._pending)
                            if available < len(batch):
                                logger.warning("Trace buffer full. Dropping oldest records.")
                            self._pending.extendleft(reversed(batch[max(0, len(batch) - available):]))
        except Exception as exc:  # noqa: BLE001 - telemetry is best effort.
            logger.warning("Trace delivery failed (%s).", type(exc).__name__)

    async def aclose(self) -> None:
        await self.flush()
        if self._owns_http:
            try:
                await self._http.aclose()
            except Exception as exc:  # noqa: BLE001 - telemetry is best effort.
                logger.warning("Trace client close failed (%s).", type(exc).__name__)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()

    def trace_step(
        self, run_id: str, agent: str, kind: TraceKind, *, step_id: int | None = None,
        parent_step: int | None = None, tool: str | None = None, input: JsonValue = None,
    ) -> AbstractAsyncContextManager[TraceRecord]:
        return trace_step(
            run_id, agent, kind, client=self, step_id=step_id,
            parent_step=parent_step, tool=tool, input=input,
        )


@asynccontextmanager
async def trace_step(
    run_id: str, agent: str, kind: TraceKind, *, client: TraceClient,
    step_id: int | None = None, parent_step: int | None = None,
    tool: str | None = None, input: JsonValue = None,
) -> AsyncIterator[TraceRecord]:
    record = TraceRecord(
        run_id=run_id, step_id=next(_step_ids) if step_id is None else step_id,
        parent_step=parent_step, agent=agent, kind=kind, tool=tool, input=input,
    )
    start = perf_counter()
    token = run_id_var.set(run_id)
    try:
        yield record
    except BaseException as exc:
        record.error = type(exc).__name__
        raise
    finally:
        record.latency_ms = (perf_counter() - start) * 1000
        try:
            await client.record(record)
        except Exception as exc:  # noqa: BLE001 - telemetry is best effort.
            logger.warning("Trace recording failed (%s).", type(exc).__name__)
        finally:
            run_id_var.reset(token)
