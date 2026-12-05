"""Discover workflow executor — generates and validates ideas."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

import httpx
from ideacommon.config import Settings

from .discover_machine import D_TERMINAL, DEvent, DState, d_transition

logger = logging.getLogger(__name__)

MAX_ROUNDS = 3
MAX_SURVIVORS = 5
MAX_PARALLEL_VALIDATE = 2


class DiscoverWorkflow:
    """Async executor for the Discover workflow."""

    def __init__(
        self,
        run_id: UUID,
        profile: dict[str, Any],
        settings: Settings,
        http: httpx.AsyncClient,
    ) -> None:
        self.run_id = run_id
        self.profile = profile
        self.settings = settings
        self.http = http
        self.state = DState.PROFILE
        self.niches: list[dict[str, Any]] = []
        self.ideas: list[dict[str, Any]] = []
        self.results: list[dict[str, Any]] = []
        self.round = 0

    async def run(self) -> dict[str, Any]:
        """Execute the full discover workflow."""
        try:
            self._advance(DEvent.PROFILE_OK)
            if self.state in D_TERMINAL:
                return self._result()
            await self._niches()
            if self.state in D_TERMINAL:
                return self._result()
            await self._ideate()
            if self.state in D_TERMINAL:
                return self._result()
            await self._gap()
            if self.state in D_TERMINAL:
                return self._result()

            while self.round < MAX_ROUNDS:
                self.round += 1
                await self._skeptic()
                if self.state in D_TERMINAL:
                    return self._result()
                await self._critic()
                if self.state in D_TERMINAL:
                    return self._result()
                await self._decide()
                if self.state == DState.SELECT:
                    break
                if self.state == DState.REVISE:
                    await self._revise()
                if self.state in D_TERMINAL:
                    return self._result()

            if self.state != DState.SELECT:
                self._advance(DEvent.DECIDED)
            await self._select()
            if self.state in D_TERMINAL:
                return self._result()
            await self._validate()
            if self.state in D_TERMINAL:
                return self._result()
            await self._rank()
        except (httpx.HTTPError, ValueError, KeyError):
            logger.exception("Discover workflow failed")
            self._advance(DEvent.ERROR)
        return self._result()

    def _advance(self, event: DEvent) -> None:
        new = d_transition(self.state, event)
        if new is not None:
            logger.info(
                "Discover %s: %s -[%s]-> %s",
                self.run_id, self.state, event, new,
            )
            self.state = new

    async def _niches(self) -> None:
        if self.settings.analyst_url:
            try:
                resp = await self.http.get(
                    f"{self.settings.analyst_url.rstrip('/')}/niches",
                    params={"limit": "10"},
                    timeout=10.0,
                )
                if resp.status_code == 200:
                    all_niches: list[dict[str, Any]] = resp.json()
                    interests = {
                        i.lower() for i in self.profile.get("interests", [])
                    }
                    if interests:
                        all_niches = [
                            n for n in all_niches
                            if str(n.get("label", "")).lower() in interests
                            or str(n.get("niche_id", "")).lower() in interests
                        ] or all_niches
                    preferred = [
                        n for n in all_niches
                        if str(n.get("trend", "")).lower() in ("rising", "flat")
                    ]
                    self.niches = (preferred or all_niches)[:3]
            except (httpx.HTTPError, ValueError):
                pass
        self._advance(DEvent.NICHES_READY)

    async def _ideate(self) -> None:
        if self.settings.ideation_url:
            try:
                resp = await self.http.post(
                    f"{self.settings.ideation_url.rstrip('/')}/ideate",
                    json={
                        "profile": self.profile,
                        "niches": self.niches,
                        "gaps": [],
                        "n": 5,
                        "avoid_titles": [],
                    },
                    timeout=30.0,
                )
                if resp.status_code == 200:
                    data: dict[str, Any] = resp.json()
                    self.ideas = data.get("ideas", [])
            except (httpx.HTTPError, ValueError):
                pass
        self._advance(DEvent.IDEAS_READY)

    async def _gap(self) -> None:
        self._advance(DEvent.GAP_READY)

    async def _skeptic(self) -> None:
        self._advance(DEvent.SKEPTIC_DONE)

    async def _critic(self) -> None:
        self._advance(DEvent.CRITIC_DONE)

    async def _decide(self) -> None:
        if self.round >= MAX_ROUNDS or not self.ideas:
            self._advance(DEvent.DECIDED)
        else:
            self._advance(DEvent.DECIDED)

    async def _revise(self) -> None:
        self._advance(DEvent.REVISED)

    async def _select(self) -> None:
        self.ideas = self.ideas[:MAX_SURVIVORS]
        self._advance(DEvent.SELECTED)

    async def _validate(self) -> None:
        if self.settings.orchestrator_url:
            for idea in self.ideas[:MAX_PARALLEL_VALIDATE]:
                try:
                    resp = await self.http.post(
                        f"{self.settings.orchestrator_url.rstrip('/')}/runs",
                        json={
                            "kind": "validate",
                            "idea_text": idea.get("pitch", idea.get("title", "")),
                            "profile": self.profile,
                        },
                        timeout=180.0,
                    )
                    if resp.status_code == 202:
                        run_data: dict[str, Any] = resp.json()
                        self.results.append({
                            "idea": idea,
                            "run_id": run_data.get("run_id"),
                            "verdict": None,
                        })
                except (httpx.HTTPError, ValueError):
                    self.results.append({
                        "idea": idea,
                        "run_id": None,
                        "verdict": None,
                    })
        else:
            for idea in self.ideas:
                self.results.append({
                    "idea": idea,
                    "run_id": None,
                    "verdict": None,
                })
        self._advance(DEvent.VALIDATED)

    async def _rank(self) -> None:
        verdict_order = {"GO": 0, "PIVOT": 1, "NO_GO": 2, "INSUFFICIENT_EVIDENCE": 3}
        self.results.sort(
            key=lambda r: (
                verdict_order.get(
                    str((r.get("verdict") or {}).get("verdict", "")), 4,
                ),
                -(r.get("verdict") or {}).get("weighted_score", 0),
            ),
        )
        self._advance(DEvent.RANKED)

    def _result(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "ideas": self.results,
            "rounds": self.round,
        }
