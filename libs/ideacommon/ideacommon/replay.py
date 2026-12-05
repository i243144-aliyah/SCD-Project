"""Replay system: load stored trace JSONL and replay/check steps."""

from __future__ import annotations

import json
import pathlib
from datetime import date, datetime


def _json_default(obj: object) -> str:
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _trace_path(run_id: str, base_dir: str | None = None) -> pathlib.Path:
    root = pathlib.Path(base_dir) if base_dir else pathlib.Path(__file__).parents[3] / "docs" / "traces"
    return root / f"{run_id}.jsonl"


def load_trace(run_id: str, base_dir: str | None = None) -> list[dict]:
    """Load trace records for a run from JSONL file."""
    path = _trace_path(run_id, base_dir)
    if not path.exists():
        return []
    records = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return records


def append_trace(run_id: str, record: dict, base_dir: str | None = None) -> None:
    """Append a trace record to the run's JSONL file."""
    path = _trace_path(run_id, base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(record) + "\n")


def replay_check(run_id: str, base_dir: str | None = None) -> dict:
    """Validate a stored trace: check step ordering, budget, errors.

    Returns a summary dict with keys: steps, errors, budget_tokens, ok.
    """
    records = load_trace(run_id, base_dir)
    if not records:
        return {"steps": 0, "errors": 0, "budget_tokens": 0, "ok": False, "message": "no trace found"}

    errors = sum(1 for r in records if r.get("error"))
    total_tokens = sum(
        (r.get("tokens_in") or 0) + (r.get("tokens_out") or 0) for r in records
    )
    # Validate step ordering (each step_id should be unique)
    step_ids = [r.get("step_id") for r in records if r.get("step_id")]
    duplicate_steps = len(step_ids) - len(set(step_ids))

    ok = errors == 0 and duplicate_steps == 0
    return {
        "steps": len(records),
        "errors": errors,
        "duplicate_steps": duplicate_steps,
        "budget_tokens": total_tokens,
        "ok": ok,
        "message": "ok" if ok else f"{errors} errors, {duplicate_steps} duplicate steps",
    }


def replay_summary(run_id: str, base_dir: str | None = None) -> dict:
    """Return a human-readable summary of a trace."""
    records = load_trace(run_id, base_dir)
    agents = sorted({r.get("agent", "") for r in records if r.get("agent")})
    tools = sorted({r.get("tool", "") for r in records if r.get("tool")})
    return {
        "run_id": run_id,
        "steps": len(records),
        "agents": agents,
        "tools": tools,
        **replay_check(run_id, base_dir),
    }
