"""Critic budget estimate route."""

from __future__ import annotations

from fastapi import APIRouter
from ideacommon.budget import BudgetTracker
from ideacommon.config import load_settings

from ..schemas import BudgetEstimateRequest, BudgetEstimateResponse

router = APIRouter(tags=["critic"])


@router.post("/budget/estimate")
async def budget_estimate(req: BudgetEstimateRequest) -> BudgetEstimateResponse:
    settings = load_settings()
    redis_url: str | None = None
    if settings.redis_url is not None:
        redis_url = settings.redis_url.get_secret_value()
    tracker = BudgetTracker(run_id=req.run_id, redis_url=redis_url)
    needs, _reason = await tracker.needs_approval()
    state = await tracker.state()
    remaining = {
        "tokens": max(0, tracker._limits.max_tokens - state.total_tokens),
        "steps": max(0, tracker._limits.max_steps - state.steps),
        "cost_usd": max(0.0, tracker._limits.max_cost_usd - state.cost_usd),
    }
    return BudgetEstimateResponse(needs_approval=needs, remaining=remaining)
