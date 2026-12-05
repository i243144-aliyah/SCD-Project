"""Revise an idea based on objections or a change description."""

from __future__ import annotations

import json
import logging
from typing import Any

from ..schemas import IdeaOut, ReviseRequest, ReviseResponse

logger = logging.getLogger(__name__)


async def revise_idea(
    req: ReviseRequest,
    llm_complete: Any,
) -> ReviseResponse:
    if llm_complete is not None:
        change_text = req.change
        if not change_text and req.objections:
            change_text = "\n".join(
                f"- [{o.severity}] {o.claim}" for o in req.objections
            )

        messages = [
            {"role": "system", "content": "You are an idea reviser. Return a JSON object with the revised idea."},
            {"role": "user", "content": (
                f"Original idea: {req.idea.title} — {req.idea.pitch}\n"
                f"Problem: {req.idea.problem}\n"
                f"Core features: {', '.join(req.idea.core_features)}\n\n"
                f"Changes to address:\n{change_text}\n\n"
                f"Return the revised idea as JSON with: title, pitch, problem, target_user, "
                f"core_features, gap_ids, evidence_ids."
            )},
        ]
        try:
            result = await llm_complete(messages)
            raw: dict[str, Any] = json.loads(result.text)
            revised = IdeaOut(
                title=str(raw.get("title", req.idea.title)),
                pitch=str(raw.get("pitch", req.idea.pitch)),
                problem=str(raw.get("problem", req.idea.problem)),
                target_user=str(raw.get("target_user", req.idea.target_user)),
                core_features=raw.get("core_features", req.idea.core_features),
                gap_ids=raw.get("gap_ids", req.idea.gap_ids),
                evidence_ids=raw.get("evidence_ids", req.idea.evidence_ids),
            )
            return ReviseResponse(idea=revised)
        except (ValueError, KeyError, TypeError):
            logger.warning("LLM revision failed, returning original")

    return ReviseResponse(idea=req.idea)


async def suggest_changes(
    idea: IdeaOut,
    candidates: list[dict[str, Any]],
    llm_complete: Any,
) -> list[dict[str, Any]]:
    suggestions: list[dict[str, Any]] = []
    if llm_complete is not None:
        cand_text = "\n".join(
            f"- Candidate {c.get('index', i)}: {json.dumps(c)}"
            for i, c in enumerate(candidates)
        )
        messages = [
            {"role": "system", "content": "You are a change suggester. Return a JSON array."},
            {"role": "user", "content": (
                f"Idea: {idea.title}\n{cand_text}\n\n"
                f"For each candidate, return: index, label, explanation."
            )},
        ]
        try:
            result = await llm_complete(messages)
            suggestions = json.loads(result.text)
        except (ValueError, KeyError, TypeError):
            logger.warning("LLM suggestion failed")

    if not suggestions:
        for i, c in enumerate(candidates):
            suggestions.append({
                "index": c.get("index", i),
                "label": f"Alternative {i + 1}",
                "explanation": "Engine-generated candidate",
            })
    return suggestions
