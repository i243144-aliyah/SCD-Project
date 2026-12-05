"""Database repository for agentops traces (ops schema)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


async def _connect(database_url: str) -> Any:
    from psycopg import AsyncConnection
    dsn = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    return await AsyncConnection.connect(dsn, options="-c statement_timeout=10000")


async def insert_trace_records(database_url: str, records: list[dict[str, Any]]) -> int:
    """Upsert trace records into ops.traces_index. Returns inserted count."""
    if not records:
        return 0
    async with await _connect(database_url) as conn, conn.cursor() as cur:
        count = 0
        for r in records:
            await cur.execute(
                """INSERT INTO ops.traces_index
                   (run_id, step_id, agent, kind, tool, tokens_in, tokens_out,
                    cost_usd, latency_ms, retries, model, cache_hit, error, ts)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (run_id, step_id) DO NOTHING""",
                (
                    r.get("run_id", ""),
                    r.get("step_id", ""),
                    r.get("agent"),
                    r.get("kind"),
                    r.get("tool"),
                    r.get("tokens_in") or 0,
                    r.get("tokens_out") or 0,
                    r.get("cost_usd") or 0.0,
                    r.get("latency_ms"),
                    r.get("retries") or 0,
                    r.get("model"),
                    bool(r.get("cache_hit")),
                    r.get("error"),
                    r.get("ts") or datetime.now(tz=UTC),
                ),
            )
            count += cur.rowcount
        # Update run summary
        for run_id in {r.get("run_id", "") for r in records}:
            await cur.execute(
                """INSERT INTO ops.run_summaries (run_id, steps, total_tokens, total_cost_usd)
                   VALUES (%s, 0, 0, 0)
                   ON CONFLICT (run_id) DO NOTHING""",
                (run_id,),
            )
            await cur.execute(
                """UPDATE ops.run_summaries SET
                   steps = (SELECT COUNT(*) FROM ops.traces_index WHERE run_id = %s),
                   total_tokens = (SELECT COALESCE(SUM(tokens_in + tokens_out),0)
                                   FROM ops.traces_index WHERE run_id = %s),
                   total_cost_usd = (SELECT COALESCE(SUM(cost_usd),0)
                                     FROM ops.traces_index WHERE run_id = %s)
                   WHERE run_id = %s""",
                (run_id, run_id, run_id, run_id),
            )
        await conn.commit()
    return count


async def get_run_trace(database_url: str, run_id: str) -> list[dict[str, Any]]:
    async with await _connect(database_url) as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT run_id, step_id, agent, kind, tool, tokens_in, tokens_out, "
            "cost_usd, latency_ms, retries, model, cache_hit, error, ts "
            "FROM ops.traces_index WHERE run_id = %s ORDER BY ts",
            (run_id,),
        )
        rows = await cur.fetchall()
    return [
        {
            "run_id": r[0], "step_id": r[1], "agent": r[2], "kind": r[3], "tool": r[4],
            "tokens_in": r[5], "tokens_out": r[6], "cost_usd": r[7], "latency_ms": r[8],
            "retries": r[9], "model": r[10], "cache_hit": r[11], "error": r[12],
            "ts": r[13].isoformat() if r[13] else None,
        }
        for r in rows
    ]


async def list_runs(database_url: str, limit: int = 50, status: str | None = None) -> list[dict[str, Any]]:
    async with await _connect(database_url) as conn, conn.cursor() as cur:
        if status:
            await cur.execute(
                "SELECT run_id, status, steps, total_tokens, total_cost_usd, "
                "started_at, finished_at, error "
                "FROM ops.run_summaries WHERE status = %s ORDER BY started_at DESC LIMIT %s",
                (status, limit),
            )
        else:
            await cur.execute(
                "SELECT run_id, status, steps, total_tokens, total_cost_usd, "
                "started_at, finished_at, error "
                "FROM ops.run_summaries ORDER BY started_at DESC LIMIT %s",
                (limit,),
            )
        rows = await cur.fetchall()
    return [
        {
            "run_id": r[0], "status": r[1], "steps": r[2], "total_tokens": r[3],
            "total_cost_usd": r[4],
            "started_at": r[5].isoformat() if r[5] else None,
            "finished_at": r[6].isoformat() if r[6] else None,
            "error": r[7],
        }
        for r in rows
    ]


async def get_run_summary(database_url: str, run_id: str) -> dict[str, Any] | None:
    async with await _connect(database_url) as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT run_id, status, steps, total_tokens, total_cost_usd, "
            "started_at, finished_at, error "
            "FROM ops.run_summaries WHERE run_id = %s",
            (run_id,),
        )
        r = await cur.fetchone()
    if r is None:
        return None
    return {
        "run_id": r[0], "status": r[1], "steps": r[2], "total_tokens": r[3],
        "total_cost_usd": r[4],
        "started_at": r[5].isoformat() if r[5] else None,
        "finished_at": r[6].isoformat() if r[6] else None,
        "error": r[7],
    }
