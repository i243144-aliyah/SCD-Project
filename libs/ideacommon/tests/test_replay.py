"""Tests for ideacommon replay system."""

from pathlib import Path

import pytest
from ideacommon.replay import append_trace, load_trace, replay_check, replay_summary


@pytest.fixture
def trace_dir(tmp_path: Path) -> str:
    return str(tmp_path)


def test_load_empty_trace(trace_dir: str) -> None:
    records = load_trace("run-missing", base_dir=trace_dir)
    assert records == []


def test_append_and_load(trace_dir: str) -> None:
    append_trace("run-1", {"run_id": "run-1", "step_id": "s1", "agent": "analyst"}, base_dir=trace_dir)
    append_trace("run-1", {"run_id": "run-1", "step_id": "s2", "agent": "scorer"}, base_dir=trace_dir)
    records = load_trace("run-1", base_dir=trace_dir)
    assert len(records) == 2
    assert records[0]["step_id"] == "s1"


def test_replay_check_ok(trace_dir: str) -> None:
    append_trace("run-ok", {"run_id": "run-ok", "step_id": "s1", "tokens_in": 100, "tokens_out": 50}, base_dir=trace_dir)
    result = replay_check("run-ok", base_dir=trace_dir)
    assert result["ok"] is True
    assert result["steps"] == 1
    assert result["errors"] == 0
    assert result["budget_tokens"] == 150


def test_replay_check_with_error(trace_dir: str) -> None:
    append_trace("run-err", {"run_id": "run-err", "step_id": "s1", "error": "timeout"}, base_dir=trace_dir)
    result = replay_check("run-err", base_dir=trace_dir)
    assert result["ok"] is False
    assert result["errors"] == 1


def test_replay_check_duplicate_steps(trace_dir: str) -> None:
    append_trace("run-dup", {"run_id": "run-dup", "step_id": "s1"}, base_dir=trace_dir)
    append_trace("run-dup", {"run_id": "run-dup", "step_id": "s1"}, base_dir=trace_dir)
    result = replay_check("run-dup", base_dir=trace_dir)
    assert result["ok"] is False
    assert result["duplicate_steps"] == 1


def test_replay_summary(trace_dir: str) -> None:
    append_trace("run-sum", {"run_id": "run-sum", "step_id": "s1", "agent": "analyst", "tool": "search"}, base_dir=trace_dir)
    result = replay_summary("run-sum", base_dir=trace_dir)
    assert result["run_id"] == "run-sum"
    assert "analyst" in result["agents"]
    assert "search" in result["tools"]


def test_no_trace_check(trace_dir: str) -> None:
    result = replay_check("no-such-run", base_dir=trace_dir)
    assert result["ok"] is False
    assert "no trace" in result["message"]
