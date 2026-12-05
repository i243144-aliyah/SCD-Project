"""Run the four scorer groups against the scorer service."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from ..schemas import DimensionScoreOut, EvidenceCandidate, IdeaInput, ProfileInput

logger = logging.getLogger(__name__)

SCORER_MAP: dict[str, list[str]] = {
    "demand": ["demand_pain"],
    "competition": ["competition", "differentiation"],
    "feasibility": ["feasibility", "learning"],
    "risk": ["risk"],
}


async def _call_scorer(
    scorer_url: str,
    rubric_id: str,
    idea: IdeaInput,
    features: dict[str, Any],
    evidence: list[EvidenceCandidate],
    http: httpx.AsyncClient,
) -> DimensionScoreOut:
    payload: dict[str, Any] = {
        "rubric_id": rubric_id,
        "idea": {"title": idea.title, "text": idea.text},
        "features": features,
        "evidence": [{"id": e.id, "text": e.text} for e in evidence],
    }
    for attempt in range(3):
        try:
            resp = await asyncio.wait_for(
                http.post(
                    f"{scorer_url.rstrip('/')}/score", json=payload, timeout=150.0,
                ),
                timeout=155.0,
            )
            if resp.status_code == 200:
                data: dict[str, Any] = resp.json()
                return DimensionScoreOut(
                    dimension=str(data.get("dimension", rubric_id)),
                    score=data.get("score"),
                    confidence=float(data.get("confidence", 0.0)),
                    evidence_ids=data.get("evidence_ids", []),
                    reason=str(data.get("reason", "")),
                    abstained=bool(data.get("abstained", False)),
                    rubric_version=str(data.get("rubric_version", "")),
                    model=str(data.get("model", "")),
                    extras=data.get("extras", {}),
                )
        except (TimeoutError, httpx.HTTPError, ValueError) as exc:
            wait = (2 ** attempt) * 0.5
            logger.warning(
                "Scorer %s attempt %d failed: %s, retrying in %.1fs",
                rubric_id, attempt + 1, exc, wait,
            )
            await asyncio.sleep(wait)

    return DimensionScoreOut(
        dimension=rubric_id,
        abstained=True,
        reason="scorer unavailable after 3 attempts",
    )


async def run_scorers(
    scorer_url: str | None,
    idea: IdeaInput,
    profile: ProfileInput,
    features: dict[str, Any],
    evidence: dict[str, list[EvidenceCandidate]],
    http: httpx.AsyncClient,
) -> list[DimensionScoreOut]:
    if not scorer_url:
        return [
            DimensionScoreOut(dimension=dim, abstained=True, reason="scorer_unavailable")
            for dims in SCORER_MAP.values()
            for dim in dims
        ]

    all_evidence: list[EvidenceCandidate] = []
    for candidates in evidence.values():
        all_evidence.extend(candidates)
    seen: set[str] = set()
    deduped: list[EvidenceCandidate] = []
    for e in all_evidence:
        if e.id not in seen:
            seen.add(e.id)
            deduped.append(e)

    tasks: list[asyncio.Task[DimensionScoreOut]] = []
    for dimensions in SCORER_MAP.values():
        for dim in dimensions:
            dim_evidence = evidence.get(dim, deduped)
            task: asyncio.Task[DimensionScoreOut] = asyncio.create_task(
                _call_scorer(scorer_url, dim, idea, features, dim_evidence, http),
            )
            tasks.append(task)

    results = await asyncio.gather(*tasks, return_exceptions=True)
    scores: list[DimensionScoreOut] = []
    for r in results:
        if isinstance(r, DimensionScoreOut):
            scores.append(r)
        elif isinstance(r, BaseException):
            logger.error("Scorer task failed: %s", r)
            scores.append(DimensionScoreOut(
                dimension="unknown",
                abstained=True,
                reason=f"scorer error: {r}",
            ))
    return scores
