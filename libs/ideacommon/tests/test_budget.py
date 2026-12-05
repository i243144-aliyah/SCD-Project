"""Tests for ideacommon BudgetTracker (no Redis — in-memory fallback)."""

import asyncio

from ideacommon.budget import BudgetLimits, BudgetState, BudgetTracker, _load_limits


def test_budget_state_total_tokens() -> None:
    s = BudgetState(tokens_in=100, tokens_out=200)
    assert s.total_tokens == 300


def test_budget_check_ok() -> None:
    async def _inner() -> None:
        tracker = BudgetTracker(run_id="run-test-ok", redis_url=None)
        tracker._limits = BudgetLimits(max_tokens=1000, max_steps=10, max_pages=5, max_cost_usd=1.0)
        allowed, reason = await tracker.check()
        assert allowed is True
        assert reason == "ok"
    asyncio.run(_inner())


def test_budget_check_state_returns_zeros_without_redis() -> None:
    async def _inner() -> None:
        tracker = BudgetTracker(run_id="run-test-state", redis_url=None)
        state = await tracker.state()
        assert state.total_tokens == 0
        assert state.steps == 0
    asyncio.run(_inner())


def test_budget_needs_approval_false_when_empty() -> None:
    async def _inner() -> None:
        tracker = BudgetTracker(run_id="run-test-approval", redis_url=None)
        needs, _reason = await tracker.needs_approval()
        assert needs is False
    asyncio.run(_inner())


def test_load_limits_returns_defaults() -> None:
    limits = _load_limits(None)
    assert limits.max_tokens > 0
    assert limits.max_steps > 0


def test_budget_limits_override() -> None:
    limits = _load_limits("niche_analyst")
    assert limits.max_tokens > 0
    assert limits.max_steps > 0
