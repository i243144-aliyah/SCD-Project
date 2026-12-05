"""Budget tracker for AgenticOps — uses Redis hash budget:{run_id}."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import yaml


@dataclass
class BudgetLimits:
    max_tokens: int = 60000
    max_pages: int = 40
    max_steps: int = 60
    max_cost_usd: float = 0.50


@dataclass
class BudgetState:
    tokens_in: int = 0
    tokens_out: int = 0
    pages: int = 0
    steps: int = 0
    cost_usd: float = 0.0

    @property
    def total_tokens(self) -> int:
        return self.tokens_in + self.tokens_out


def _load_limits(run_type: str | None = None) -> BudgetLimits:
    import pathlib
    cfg_path = pathlib.Path(__file__).parents[3] / "config" / "budgets.yaml"
    if not cfg_path.exists():
        return BudgetLimits()
    with open(cfg_path) as f:
        cfg = yaml.safe_load(f) or {}
    defaults = cfg.get("defaults", {})
    limits = BudgetLimits(
        max_tokens=defaults.get("max_tokens", 60000),
        max_pages=defaults.get("max_pages", 40),
        max_steps=defaults.get("max_steps", 60),
        max_cost_usd=defaults.get("max_cost_usd", 0.50),
    )
    if run_type:
        override = cfg.get("overrides", {}).get(run_type, {})
        if override.get("max_tokens"):
            limits.max_tokens = override["max_tokens"]
        if override.get("max_steps"):
            limits.max_steps = override["max_steps"]
    return limits


class BudgetTracker:
    """Track budget usage for a single run, backed by Redis."""

    _KEY_PREFIX = "budget:"

    def __init__(self, run_id: str, redis_url: str | None, run_type: str | None = None):
        self.run_id = run_id
        self._redis_url = redis_url
        self._limits = _load_limits(run_type)
        self._redis: Any = None

    async def _get_redis(self) -> Any:
        if self._redis is None and self._redis_url:
            try:
                import redis.asyncio as aioredis  # type: ignore[import-untyped]
                self._redis = await aioredis.from_url(self._redis_url, decode_responses=True)
            except (ImportError, OSError):
                logging.getLogger(__name__).debug("Redis unavailable", exc_info=True)
        return self._redis

    def _key(self) -> str:
        return f"{self._KEY_PREFIX}{self.run_id}"

    async def add(
        self,
        tokens_in: int = 0,
        tokens_out: int = 0,
        pages: int = 0,
        steps: int = 1,
        cost_usd: float = 0.0,
    ) -> BudgetState:
        """Add usage and return current totals."""
        r = await self._get_redis()
        if r is not None:
            pipe = r.pipeline()
            pipe.hincrbyfloat(self._key(), "tokens_in", tokens_in)
            pipe.hincrbyfloat(self._key(), "tokens_out", tokens_out)
            pipe.hincrbyfloat(self._key(), "pages", pages)
            pipe.hincrbyfloat(self._key(), "steps", steps)
            pipe.hincrbyfloat(self._key(), "cost_usd", cost_usd)
            pipe.expire(self._key(), 86400 * 7)
            await pipe.execute()
            return await self.state()
        # In-memory fallback
        return BudgetState(
            tokens_in=tokens_in, tokens_out=tokens_out,
            pages=pages, steps=steps, cost_usd=cost_usd,
        )

    async def state(self) -> BudgetState:
        r = await self._get_redis()
        if r is not None:
            h = await r.hgetall(self._key())
            return BudgetState(
                tokens_in=int(float(h.get("tokens_in", 0))),
                tokens_out=int(float(h.get("tokens_out", 0))),
                pages=int(float(h.get("pages", 0))),
                steps=int(float(h.get("steps", 0))),
                cost_usd=float(h.get("cost_usd", 0)),
            )
        return BudgetState()

    async def check(self) -> tuple[bool, str]:
        """Return (allowed, reason). allowed=False means budget exceeded."""
        s = await self.state()
        if s.total_tokens >= self._limits.max_tokens:
            return False, f"token budget exceeded ({s.total_tokens}/{self._limits.max_tokens})"
        if s.pages >= self._limits.max_pages:
            return False, f"page budget exceeded ({s.pages}/{self._limits.max_pages})"
        if s.steps >= self._limits.max_steps:
            return False, f"step budget exceeded ({s.steps}/{self._limits.max_steps})"
        if s.cost_usd >= self._limits.max_cost_usd:
            return False, f"cost budget exceeded (${s.cost_usd:.4f}/${self._limits.max_cost_usd})"
        return True, "ok"

    async def needs_approval(self) -> tuple[bool, str]:
        """Return True if usage is at 80% of any limit (soft warning)."""
        s = await self.state()
        if s.total_tokens >= self._limits.max_tokens * 0.8:
            return True, "approaching token limit"
        if s.steps >= self._limits.max_steps * 0.8:
            return True, "approaching step limit"
        if s.cost_usd >= self._limits.max_cost_usd * 0.8:
            return True, "approaching cost limit"
        return False, "ok"
