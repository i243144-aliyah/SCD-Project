"""Idea generation service."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from ..schemas import IdeaOut, IdeateRequest, IdeateResponse

logger = logging.getLogger(__name__)


def _validate_idea(
    idea: dict[str, Any],
    valid_gap_ids: set[str],
    avoid_titles: set[str],
) -> IdeaOut | None:
    title = str(idea.get("title", ""))
    if title.lower() in avoid_titles:
        return None
    gap_ids = idea.get("gap_ids", [])
    if not isinstance(gap_ids, list):
        return None
    valid_gaps = [g for g in gap_ids if g in valid_gap_ids]
    if not valid_gaps:
        return None
    evidence_ids = idea.get("evidence_ids", [])
    if not isinstance(evidence_ids, list):
        evidence_ids = []
    return IdeaOut(
        title=title,
        pitch=str(idea.get("pitch", "")),
        problem=str(idea.get("problem", "")),
        target_user=str(idea.get("target_user", "")),
        core_features=idea.get("core_features", []),
        gap_ids=valid_gaps,
        evidence_ids=evidence_ids,
    )


async def check_copy(
    idea: IdeaOut,
    kb_url: str | None,
    http: httpx.AsyncClient,
    threshold: float = 0.9,
) -> bool:
    if not kb_url:
        return False
    try:
        resp = await http.get(
            f"{kb_url.rstrip('/')}/neighbors",
            params={"q": idea.title, "limit": "5"},
            timeout=10.0,
        )
        if resp.status_code == 200:
            results: list[dict[str, Any]] = resp.json()
            for card in results:
                sim = float(card.get("score", card.get("similarity", 0.0)))
                if sim >= threshold:
                    return True
    except (httpx.HTTPError, ValueError, KeyError):
        pass
    return False


async def generate_ideas(
    req: IdeateRequest,
    kb_url: str | None,
    llm_complete: Any,
    http: httpx.AsyncClient,
) -> IdeateResponse:
    valid_gap_ids = {g.gap_id for g in req.gaps}
    avoid_set = {t.lower() for t in req.avoid_titles}
    dropped = 0

    if llm_complete is not None:
        gap_text = "\n".join(
            f"- {g.gap_id}: {g.niche_a} vs {g.niche_b} (sim={g.similarity:.2f})"
            for g in req.gaps
        )
        niche_text = "\n".join(
            f"- {n.niche_id}: {n.label} (trend={n.trend})" for n in req.niches
        )
        profile_text = (
            f"Skills: {', '.join(req.profile.skills) or 'none'}\n"
            f"Hours/week: {req.profile.hours_per_week}, "
            f"Weeks: {req.profile.weeks_available}, "
            f"Team size: {req.profile.team_size}\n"
            f"Compute: {req.profile.compute}, Goal: {req.profile.goal}"
        )
        messages = [
            {"role": "system", "content": "You are an idea generator. Return a JSON array of idea objects."},
            {"role": "user", "content": (
                f"Profile:\n{profile_text}\n\n"
                f"Niches:\n{niche_text}\n\n"
                f"Gaps:\n{gap_text}\n\n"
                f"Generate {req.n} product ideas. Each must cite gap_ids and evidence_ids."
            )},
        ]
        try:
            result = await llm_complete(messages)
            import json
            raw_ideas: list[dict[str, Any]] = json.loads(result.text)
            ideas: list[IdeaOut] = []
            for raw in raw_ideas:
                validated = _validate_idea(raw, valid_gap_ids, avoid_set)
                if validated is None:
                    dropped += 1
                    continue
                is_copy = await check_copy(validated, kb_url, http)
                if is_copy:
                    dropped += 1
                    continue
                ideas.append(validated)
            return IdeateResponse(ideas=ideas[:req.n], dropped_count=dropped)
        except (ValueError, KeyError, TypeError):
            logger.warning("LLM ideation failed, returning empty")

    return IdeateResponse(ideas=[], dropped_count=dropped)
