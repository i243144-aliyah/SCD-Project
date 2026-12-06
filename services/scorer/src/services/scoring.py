"""Score an idea on a dimension using LLM + rubric with fallback chain."""

from __future__ import annotations

import html
import json
import logging
import re
from pathlib import Path
from typing import Any

import yaml
from ideacommon.config import Settings
from ideacommon.llm import LLMClient, LLMInvalidOutput
from ideacommon.metrics import fallbacks_total

from ..schemas import ScoreRequest, ScoreResponse
from .finetuned import FineTunedScorer
from .rubrics import get_rubric

logger = logging.getLogger(__name__)

_PROMPT_DATA = yaml.safe_load(
    Path(__file__).with_name("prompt_v2.yaml").read_text(encoding="utf-8"),
)
if (
    not isinstance(_PROMPT_DATA, dict)
    or _PROMPT_DATA.get("version") != "scorer_prompt@v2"
    or not isinstance(_PROMPT_DATA.get("system"), str)
    or not isinstance(_PROMPT_DATA.get("user"), str)
):
    raise ValueError("Invalid scorer prompt version file")
PROMPT_VERSION = _PROMPT_DATA["version"]


def _build_messages(
    rubric: dict[str, Any],
    req: ScoreRequest,
) -> list[dict[str, str]]:
    dimension = rubric["dimension"]
    version = rubric.get("version", 1)
    rubric_context = json.dumps({
        "scale": rubric.get("scale", "0-5"),
        "anchors": rubric.get("anchors", {}),
        "features": rubric.get("features", []),
        "output_schema": rubric.get("output_schema", {}),
    }, ensure_ascii=False)

    system_msg = _PROMPT_DATA["system"].format(
        dimension=dimension,
        rubric_version=version,
        prompt_version=PROMPT_VERSION,
    )

    evidence_block = "\n".join(
        f'<data source="{html.escape(e.source, quote=True)}" '
        f'id="{html.escape(e.id, quote=True)}">{html.escape(e.text)}</data>'
        for e in req.evidence
    )

    safe_features = {
        key: value for key, value in req.features.items() if key != "evidence"
    }
    features_str = json.dumps(safe_features) if safe_features else "{}"

    user_msg = _PROMPT_DATA["user"].format(
        rubric_context=rubric_context,
        idea_title=html.escape(req.idea.title),
        idea_text=html.escape(req.idea.text),
        features=html.escape(features_str),
        evidence=f"\nEVIDENCE:\n{evidence_block}" if evidence_block else "",
    )

    return [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg},
    ]


def _validate_evidence_ids(
    output_ids: list[str], valid_ids: set[str],
) -> list[str]:
    return [eid for eid in output_ids if eid in valid_ids]


def _parse_score_output(
    text: str, rubric: dict[str, Any], valid_evidence_ids: set[str],
) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"```\s*$", "", cleaned)

    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise LLMInvalidOutput("Expected JSON object")

    evidence_ids = parsed.get("evidence_ids", [])
    if isinstance(evidence_ids, list):
        parsed["evidence_ids"] = _validate_evidence_ids(evidence_ids, valid_evidence_ids)
    else:
        parsed["evidence_ids"] = []

    score = parsed.get("score")
    if score is not None:
        score = float(score)
        parsed["score"] = max(0.0, min(5.0, score))

    confidence = parsed.get("confidence")
    if confidence is not None:
        parsed["confidence"] = max(0.0, min(1.0, float(confidence)))

    return parsed


async def score_idea(
    req: ScoreRequest,
    llm: LLMClient,
    settings: Settings,
    finetuned: FineTunedScorer | None = None,
) -> ScoreResponse:
    rubric = get_rubric(req.rubric_id)
    if rubric is None:
        return ScoreResponse(
            dimension=req.rubric_id.split("@")[0] if "@" in req.rubric_id else req.rubric_id,
            abstained=True,
            reason=f"rubric not found: {req.rubric_id}",
        )

    dimension = rubric["dimension"]
    version = rubric.get("version", 1)
    valid_evidence_ids = {e.id for e in req.evidence}

    messages = _build_messages(rubric, req)

    backends = _get_backend_chain(settings)
    last_error = ""

    for i, model in enumerate(backends):
        try:
            if model == "finetuned":
                if finetuned is None:
                    raise RuntimeError("Fine-tuned model is not available")
                result = await finetuned.complete(
                    messages,
                    schema=rubric["output_schema"],
                    temperature=0.0,
                    max_tokens=512,
                )
            else:
                result = await llm.complete(
                    messages,
                    model=model,
                    temperature=0.0,
                    max_tokens=512,
                )
            parsed = _parse_score_output(result.text, rubric, valid_evidence_ids)

            if not parsed.get("evidence_ids") and valid_evidence_ids:
                return ScoreResponse(
                    dimension=dimension,
                    abstained=True,
                    score=None,
                    confidence=0.0,
                    evidence_ids=[],
                    reason="no valid evidence ids in output",
                    rubric_version=f"{dimension}@v{version}",
                    model=result.model,
                )

            extras: dict[str, Any] = {}
            if dimension == "competition" and "duplicate" in parsed:
                extras["duplicate"] = parsed["duplicate"]
            if dimension == "feasibility":
                if "complexity_multiplier" in parsed:
                    extras["complexity_multiplier"] = parsed["complexity_multiplier"]
                if "estimated_hours" in parsed:
                    extras["estimated_hours"] = parsed["estimated_hours"]
            if dimension == "risk" and "blockers" in parsed:
                extras["blockers"] = parsed["blockers"]

            return ScoreResponse(
                dimension=dimension,
                score=parsed.get("score"),
                confidence=parsed.get("confidence", 0.0),
                evidence_ids=parsed.get("evidence_ids", []),
                reason=parsed.get("reason", ""),
                rubric_version=f"{dimension}@v{version}",
                model=result.model,
                extras=extras,
            )
        except (
            LLMInvalidOutput, json.JSONDecodeError, ValueError, TimeoutError, OSError,
            RuntimeError,
        ) as exc:
            last_error = str(exc)
            logger.warning("Scoring attempt %d failed (%s): %s", i + 1, model, exc)
            if i < len(backends) - 1:
                fallbacks_total.inc()

    return ScoreResponse(
        dimension=dimension,
        abstained=True,
        reason=f"all backends failed: {last_error}",
        rubric_version=f"{dimension}@v{version}",
        model="",
    )


def _get_backend_chain(settings: Settings) -> list[str]:
    import os
    backend = os.environ.get("SCORER_BACKEND", "ollama_base")
    if backend == "finetuned":
        return ["finetuned", settings.llm_model_agent, settings.llm_model_large]
    chain: list[str] = []
    chain.append(settings.llm_model_agent)
    chain.append(settings.llm_model_agent)
    chain.append(settings.llm_model_large)
    return chain
