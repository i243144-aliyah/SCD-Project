"""Agentops trace routes: POST /trace + GET /runs, /runs/{id}/trace, /runs/{id}/summary, /registry."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Path, Query, Response
from ideacommon.schemas import TraceRecord

from ..repositories.traces import (
    get_run_summary,
    get_run_trace,
    insert_trace_records,
    list_runs,
)
from ..services.trace_log import log_records


def make_router(database_url: str | None) -> APIRouter:
    router = APIRouter(tags=["agentops"])

    def _db() -> str:
        if not database_url:
            raise HTTPException(503, detail="database unavailable")
        return database_url

    @router.post("/trace", status_code=204)
    async def collect_trace(records: list[TraceRecord]) -> Response:
        log_records(records)
        # Persist to DB and JSONL
        rows = [r.model_dump() for r in records]
        try:
            await insert_trace_records(_db(), rows)
        except (OSError, RuntimeError):
            pass  # Non-fatal: logging already captured it
        # Append to JSONL
        from ideacommon.replay import append_trace
        for row in rows:
            if row.get("run_id"):
                try:
                    append_trace(row["run_id"], row)
                except OSError:
                    pass
        return Response(status_code=204)

    @router.get("/runs")
    async def list_runs_endpoint(
        limit: int = Query(50, ge=1, le=500),
        status: str | None = Query(None),
    ) -> list[dict]:
        return await list_runs(_db(), limit=limit, status=status)

    @router.get("/runs/{run_id}/trace")
    async def get_trace(run_id: str = Path(...)) -> list[dict]:
        rows = await get_run_trace(_db(), run_id)
        if not rows:
            raise HTTPException(404, detail="run not found or no trace records")
        return rows

    @router.get("/runs/{run_id}/summary")
    async def get_summary(run_id: str = Path(...)) -> dict:
        row = await get_run_summary(_db(), run_id)
        if row is None:
            raise HTTPException(404, detail="run not found")
        return row

    @router.get("/registry")
    async def get_registry() -> dict:
        from ideacommon.registry import list_entries
        return {"entries": list_entries()}

    return router
