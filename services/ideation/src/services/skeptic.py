"""Skeptic service — raises objections against an idea."""

from __future__ import annotations

import json
import logging
from typing import Any

from ..schemas import ObjectionOut, SkepticRequest, SkepticResponse

logger = logging.getLogger(__name__)


async def run_skeptic(
    req: SkepticRequest,
    llm_complete: Any,
) -> SkepticResponse:
    dropped = 0

    if llm_complete is not None:
        evidence_text = "\n".join(
            f"- {e.get('id', '')}: {e.get('text', '')[:200]}" for e in req.evidence
        )
        scores_text = "\n".join(
            f"- {s.get('dimension', '')}: {s.get('score', '?')}" for s in req.scores
        )
        messages = [
            {"role": "system", "content": "You are a skeptic. Return a JSON array of objection objects."},
            {"role": "user", "content": (
                f"Idea: {req.idea.title} — {req.idea.pitch}\n\n"
                f"Scores:\n{scores_text}\n\n"
                f"Evidence:\n{evidence_text}\n\n"
                f"Raise objections. Each needs objection_id, dimension, claim, evidence_ids[], severity."
            )},
        ]
        try:
            result = await llm_complete(messages)
            raw_objections: list[dict[str, Any]] = json.loads(result.text)
            objections: list[ObjectionOut] = []
            for raw in raw_objections:
                evidence_ids = raw.get("evidence_ids", [])
                if not isinstance(evidence_ids, list) or not evidence_ids:
                    dropped += 1
                    continue
                severity = raw.get("severity", "minor")
                if severity not in ("minor", "major", "fatal"):
                    severity = "minor"
                objections.append(ObjectionOut(
                    objection_id=str(raw.get("objection_id", f"obj_{len(objections)}")),
                    dimension=str(raw.get("dimension", "unknown")),
                    claim=str(raw.get("claim", "")),
                    evidence_ids=evidence_ids,
                    severity=severity,
                ))
            return SkepticResponse(objections=objections, dropped_count=dropped)
        except (ValueError, KeyError, TypeError):
            logger.warning("LLM skeptic failed")

    return SkepticResponse(objections=[], dropped_count=dropped)
