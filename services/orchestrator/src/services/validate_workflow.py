"""Validate workflow executor — drives the state machine with real service calls."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

import httpx
from ideacommon.config import Settings

from .state_machine import TERMINAL_STATES, Event, State, transition

logger = logging.getLogger(__name__)


class ValidateWorkflow:
    """Async executor that walks through the validate state machine."""

    def __init__(
        self,
        run_id: UUID,
        idea_text: str,
        profile: dict[str, Any],
        settings: Settings,
        http: httpx.AsyncClient,
        idea_id: UUID | None = None,
        idea_version: int | None = None,
    ) -> None:
        self.run_id = run_id
        self.idea_text = idea_text
        self.profile = profile
        self.settings = settings
        self.http = http
        self.idea_id = idea_id
        self.idea_version = idea_version
        self.state = State.INTAKE
        self.features: dict[str, Any] = {}
        self.scores: list[dict[str, Any]] = []
        self.evidence: dict[str, Any] = {}
        self.verdict: dict[str, Any] = {}

    async def run(self) -> dict[str, Any]:
        """Execute the full workflow; return the final result dict."""
        try:
            await self._intake()
            if self.state in TERMINAL_STATES:
                return self._result()
            await self._evidence()
            if self.state in TERMINAL_STATES:
                return self._result()
            await self._features()
            if self.state in TERMINAL_STATES:
                return self._result()
            await self._scoring()
            if self.state in TERMINAL_STATES:
                return self._result()
            await self._verdict()
            if self.state in TERMINAL_STATES:
                return self._result()
            await self._challenge()
            if self.state in TERMINAL_STATES:
                return self._result()
            await self._whatif()
            if self.state in TERMINAL_STATES:
                return self._result()
            await self._card()
        except (httpx.HTTPError, ValueError, KeyError):
            logger.exception("Workflow failed")
            self._advance(Event.ERROR)
        return self._result()

    def _advance(self, event: Event) -> None:
        new = transition(self.state, event)
        if new is not None:
            logger.info(
                "Run %s: %s -[%s]-> %s", self.run_id, self.state, event, new,
            )
            self.state = new

    async def _intake(self) -> None:
        if self.settings.critic_url:
            try:
                resp = await self.http.post(
                    f"{self.settings.critic_url.rstrip('/')}/guard/input",
                    json={"text": self.idea_text, "kind": "idea"},
                    timeout=10.0,
                )
                if resp.status_code == 200:
                    body: dict[str, Any] = resp.json()
                    if not body.get("allowed", True):
                        self._advance(Event.ERROR)
                        return
            except (httpx.HTTPError, ValueError):
                pass
        self._advance(Event.INPUT_OK)

    async def _evidence(self) -> None:
        if self.settings.kb_url:
            try:
                resp = await self.http.get(
                    f"{self.settings.kb_url.rstrip('/')}/search",
                    params={"q": self.idea_text[:300], "limit": "20"},
                    timeout=15.0,
                )
                if resp.status_code == 200:
                    self.evidence = {"results": resp.json()}
            except (httpx.HTTPError, ValueError):
                pass
        self._advance(Event.EVIDENCE_READY)

    async def _features(self) -> None:
        if self.settings.validators_url:
            try:
                resp = await self.http.post(
                    f"{self.settings.validators_url.rstrip('/')}/features",
                    json={
                        "idea": {"title": "", "text": self.idea_text},
                        "profile": self.profile,
                    },
                    timeout=30.0,
                )
                if resp.status_code == 200:
                    self.features = resp.json()
            except (httpx.HTTPError, ValueError):
                pass
        self._advance(Event.FEATURES_READY)

    async def _scoring(self) -> None:
        if not self.settings.validators_url:
            raise ValueError("Validators service is not configured")

        evidence_list: list[Any] = []
        raw = self.evidence.get("results")
        if isinstance(raw, list):
            evidence_list = raw
        resp = await self.http.post(
            f"{self.settings.validators_url.rstrip('/')}/scorers/all/run",
            json={
                "idea": {"title": "", "text": self.idea_text},
                "profile": self.profile,
                "features": self.features,
                "evidence": evidence_list,
            },
            timeout=600.0,
        )
        resp.raise_for_status()
        scores = resp.json()
        if not isinstance(scores, list) or len(scores) != 6:
            raise ValueError("Scorer service must return exactly six dimension scores")
        self.scores = scores
        self._advance(Event.SCORES_READY)

    async def _verdict(self) -> None:
        if not self.settings.verdict_url or not self.settings.validators_url:
            raise ValueError("Validators and verdict services must be configured")

        gate_resp = await self.http.post(
            f"{self.settings.validators_url.rstrip('/')}/gate_inputs",
            json={"features": self.features, "scores": self.scores},
            timeout=10.0,
        )
        gate_resp.raise_for_status()
        gate_inputs: dict[str, Any] = gate_resp.json()

        verdict_resp = await self.http.post(
            f"{self.settings.verdict_url.rstrip('/')}/verdict",
            json={
                "run_id": str(self.run_id),
                "idea_id": str(self.idea_id or self.run_id),
                "version": self.idea_version if self.idea_version is not None else 1,
                "profile_version": 1,
                "rubric_set_version": "v1",
                "goal": self.profile.get("goal", "portfolio"),
                "scores": self.scores,
                "gate_inputs": gate_inputs,
            },
            timeout=10.0,
        )
        verdict_resp.raise_for_status()
        self.verdict = verdict_resp.json()
        if not isinstance(self.verdict, dict) or not self.verdict:
            raise ValueError("Verdict service returned an empty verdict")
        self._advance(Event.VERDICT_READY)

    async def _challenge(self) -> None:
        # TODO(P22): Call ideation /skeptic and critic /objections/review
        self._advance(Event.CHALLENGE_DONE)

    async def _whatif(self) -> None:
        # TODO(P22): Call engine /whatif and ideation /suggest
        self._advance(Event.WHATIF_DONE)

    async def _card(self) -> None:
        self._advance(Event.CARD_READY)

    def _result(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "verdict": self.verdict,
            "features": self.features,
            "scores": self.scores,
        }
