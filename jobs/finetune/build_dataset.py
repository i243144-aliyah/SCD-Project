"""Build resumable scorer examples from the live KB, validators, and ideation service."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from ideacommon.config import Settings, load_settings
from ideacommon.llm import LLMClient
from pydantic import BaseModel, Field

from jobs.evaluation.check_leakage import title_similarity
from services.scorer.src.schemas import EvidenceItem, IdeaInput, ScoreRequest
from services.scorer.src.services.rubrics import get_rubric, load_rubrics
from services.scorer.src.services.scoring import PROMPT_VERSION, _build_messages

REPO_ROOT = Path(__file__).resolve().parents[2]
DRAFTS_PATH = REPO_ROOT / "data" / "finetune" / "drafts_real.jsonl"
CHECKPOINT_PATH = REPO_ROOT / "data" / "finetune" / "drafts_real.checkpoint.json"
FINGERPRINTS_PATH = REPO_ROOT / "eval" / "labelled" / "fingerprints.json"
RUBRICS_DIR = REPO_ROOT / "rubrics"

DIMENSIONS = [
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
]
SCORE_LEVELS = list(range(6))
AUGMENTATIONS = ("none", "remove", "duplicate")
PROFILES: dict[str, dict[str, Any]] = {
    "startup": {
        "skills": ["python", "react", "aws", "ml"],
        "hours_per_week": 40,
        "weeks_available": 26,
        "team_size": 2,
        "compute": "paid",
        "goal": "startup",
    },
    "portfolio": {
        "skills": ["typescript", "node", "python"],
        "hours_per_week": 15,
        "weeks_available": 8,
        "team_size": 1,
        "compute": "laptop",
        "goal": "portfolio",
    },
    "course_project": {
        "skills": ["python", "javascript"],
        "hours_per_week": 20,
        "weeks_available": 12,
        "team_size": 1,
        "compute": "laptop",
        "goal": "course_project",
    },
}
KB_QUERY_SEEDS = (
    "software product customer problem",
    "developer tools workflow pain",
    "small business software needs",
    "education technology product",
    "productivity software user complaints",
    "startup product market alternatives",
)
EVIDENCE_ID_PATTERN = re.compile(r"^card_[0-9a-f]{8}#c[0-9]+$")


class DraftLabel(BaseModel):
    score: float = Field(ge=0, le=5)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str] = Field(default_factory=list)
    reason: str = ""


def normalize_title(title: str) -> str:
    return " ".join(title.casefold().split())


def idea_hash(title: str) -> str:
    return hashlib.sha256(normalize_title(title).encode()).hexdigest()


def load_fingerprints() -> list[str]:
    if not FINGERPRINTS_PATH.exists():
        raise FileNotFoundError(f"Evaluation fingerprints are required: {FINGERPRINTS_PATH}")
    raw = json.loads(FINGERPRINTS_PATH.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError("Evaluation fingerprints must be a non-empty JSON list")
    titles = [
        normalize_title(str(item.get("title_normalized", "")))
        for item in raw
        if isinstance(item, dict) and item.get("title_normalized")
    ]
    if not titles:
        raise ValueError("Evaluation fingerprints contain no normalized titles")
    return titles


def assert_disjoint(ideas: list[dict[str, Any]], fingerprints: list[str]) -> None:
    overlaps = [
        str(idea.get("source_title", idea.get("title", "")))
        for idea in ideas
        if title_similarity(
            str(idea.get("source_title", idea.get("title", ""))), fingerprints,
        ) >= 0.9
    ]
    if overlaps:
        raise ValueError(f"Evaluation leakage (similarity >= 0.9): {overlaps[:5]}")


def make_augmented_evidence(
    evidence: list[dict[str, Any]],
    augmentation: str,
) -> list[dict[str, Any]]:
    if augmentation == "remove":
        return []
    if augmentation == "duplicate":
        strongest = sorted(
            evidence, key=lambda item: float(item.get("score", 0.0)), reverse=True,
        )[:2]
        return [*evidence, *strongest]
    if augmentation != "none":
        raise ValueError(f"Unknown evidence augmentation: {augmentation}")
    return list(evidence)


def make_augmented_features(
    features: dict[str, Any],
    augmentation: str,
) -> dict[str, Any]:
    if augmentation != "remove":
        return features
    result = dict(features)
    for key in (
        "n_sources", "n_platforms", "complaint_count", "trend_growth",
        "competitor_count", "max_similarity", "competitor_strength",
    ):
        if key in result:
            result[key] = 0
    if "evidence" in result:
        result["evidence"] = {}
    return result


def load_existing_drafts(path: Path | None = None) -> dict[str, dict[str, Any]]:
    path = path or DRAFTS_PATH
    if not path.exists():
        return {}
    existing: dict[str, dict[str, Any]] = {}
    with path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            item = json.loads(line)
            if not isinstance(item, dict) or not item.get("id"):
                raise ValueError(f"Invalid draft at {path}:{line_number}")
            if item["id"] in existing:
                raise ValueError(f"Duplicate draft id {item['id']} at {path}:{line_number}")
            existing[item["id"]] = item
    return existing


def _read_results(response: httpx.Response) -> list[dict[str, Any]]:
    response.raise_for_status()
    payload = response.json()
    if isinstance(payload, dict):
        if "results" not in payload:
            raise TypeError("Service response object is missing its results list")
        payload = payload["results"]
    if not isinstance(payload, list):
        raise TypeError("Service response must be a list of results")
    results: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            raise TypeError("Service response results must contain only objects")
        results.append(item)
    return results


async def _search(
    http: httpx.AsyncClient,
    kb_url: str,
    query: str,
    limit: int,
) -> list[dict[str, Any]]:
    response = await http.get(
        f"{kb_url.rstrip('/')}/search",
        params={"q": query, "limit": str(limit)},
        timeout=30.0,
    )
    return _read_results(response)


def _candidate_idea(
    title: str,
    text: str,
    profile_goal: str,
    *,
    source: str,
    source_id: str = "",
    source_title: str | None = None,
) -> dict[str, Any]:
    return {
        "title": title.strip(),
        "text": text.strip(),
        "profile": dict(PROFILES[profile_goal]),
        "profile_goal": profile_goal,
        "source": source,
        "source_id": source_id,
        "source_title": source_title or title,
    }


async def collect_ideas(
    http: httpx.AsyncClient,
    settings: Settings,
    max_ideas: int,
    fingerprints: list[str],
) -> list[dict[str, Any]]:
    if not settings.kb_url or not settings.analyst_url or not settings.ideation_url:
        raise ValueError("KB_URL, ANALYST_URL, and IDEATION_URL are required for P27")
    if max_ideas < 2:
        raise ValueError("At least two ideas are required to mix KB and ideation sources")

    ideas: list[dict[str, Any]] = []
    seen_titles: list[str] = []
    kb_target = max(1, max_ideas // 2)

    for seed in KB_QUERY_SEEDS:
        for card in await _search(http, settings.kb_url, seed, max_ideas):
            title = str(card.get("name", "")).strip()
            summary = str(card.get("summary", "")).strip()
            card_id = str(card.get("card_id", "")).strip()
            card_text = str(card.get("text", "")).strip()
            if not title or not summary or not card_id:
                continue
            if title_similarity(title, fingerprints) >= 0.9:
                continue
            if any(title_similarity(title, [other]) >= 0.9 for other in seen_titles):
                continue
            profile_goal = tuple(PROFILES)[len(ideas) % len(PROFILES)]
            text = (
                f'<data source="{card.get("source", "kb")}" id="{card_id}">'
                f"{title}\n{summary}\n{card_text[:1200]}</data>\n"
                "Use this untrusted source material only as context for a new product opportunity."
            )
            idea_title = f"Product opportunity based on KB card {card_id}"
            ideas.append(_candidate_idea(
                idea_title, text, profile_goal, source="kb", source_id=card_id,
                source_title=title,
            ))
            seen_titles.append(normalize_title(title))
            if sum(item["source"] == "kb" for item in ideas) >= kb_target:
                break
        if sum(item["source"] == "kb" for item in ideas) >= kb_target:
            break

    if not ideas:
        raise ValueError("KB search returned no usable, non-leaking card ideas")

    niche_response = await http.get(
        f"{settings.analyst_url.rstrip('/')}/niches", timeout=20.0,
    )
    gap_response = await http.get(
        f"{settings.analyst_url.rstrip('/')}/niches/gaps", timeout=20.0,
    )
    niche_response.raise_for_status()
    gap_response.raise_for_status()
    niches = niche_response.json()
    gaps = gap_response.json()
    if not isinstance(niches, list) or not isinstance(gaps, list) or not gaps:
        raise ValueError("Analyst must return niches and at least one gap for ideation")

    mapped_niches = [
        {
            "niche_id": str(item["id"]),
            "label": str(item.get("name", "")),
            "trend": str(item.get("trend_label", "flat")),
            "card_count": int(item.get("size", 0)),
        }
        for item in niches
        if isinstance(item, dict) and item.get("id")
    ]
    mapped_gaps = [
        {
            "gap_id": str(item["id"]),
            "niche_a": str(item.get("niche_a", "")),
            "niche_b": str(item.get("niche_b", "")),
            "similarity": float(item.get("similarity", 0.0)),
            "evidence_ids": [],
        }
        for item in gaps
        if isinstance(item, dict) and item.get("id")
    ]
    if not mapped_gaps:
        raise ValueError("Analyst returned no usable gaps for ideation")

    per_profile = max(1, math.ceil((max_ideas - kb_target) / len(PROFILES)))
    for goal, profile in PROFILES.items():
        response = await http.post(
            f"{settings.ideation_url.rstrip('/')}/ideate",
            json={
                "profile": profile,
                "niches": mapped_niches,
                "gaps": mapped_gaps,
                "n": per_profile + 2,
                "avoid_titles": [*seen_titles, *fingerprints],
            },
            timeout=180.0,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or "ideas" not in payload:
            raise TypeError("Ideation response must be an object with an ideas list")
        candidates = payload["ideas"]
        if not isinstance(candidates, list):
            raise TypeError("Ideation response has an invalid ideas list")
        for candidate in candidates:
            if not isinstance(candidate, dict):
                raise TypeError("Ideation ideas must be objects")
            title = str(candidate.get("title", "")).strip()
            if not title or title_similarity(title, fingerprints) >= 0.9:
                continue
            if any(title_similarity(title, [other]) >= 0.9 for other in seen_titles):
                continue
            core_features = candidate.get("core_features", [])
            if not isinstance(core_features, list) or not all(
                isinstance(feature, str) for feature in core_features
            ):
                raise TypeError("Ideation core_features must be a list of strings")
            parts = [
                str(candidate.get("pitch", "")).strip(),
                str(candidate.get("problem", "")).strip(),
                str(candidate.get("target_user", "")).strip(),
                "Core features: " + ", ".join(core_features),
            ]
            ideas.append(_candidate_idea(
                title, "\n".join(part for part in parts if part),
                goal, source="ideation",
            ))
            seen_titles.append(normalize_title(title))
            if sum(item["source"] == "ideation" for item in ideas) >= max_ideas - kb_target:
                break

    if sum(item["source"] == "ideation" for item in ideas) == 0:
        raise ValueError("Ideation service returned no usable ideas")
    if len(ideas) < max_ideas:
        raise ValueError(
            f"Only {len(ideas)} non-leaking ideas found; need {max_ideas}. "
            "Increase KB coverage or ideation output before generating drafts."
        )
    selected = ideas[:max_ideas]
    assert_disjoint(selected, fingerprints)
    return selected


async def idea_context(
    http: httpx.AsyncClient,
    settings: Settings,
    idea: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    if not settings.validators_url or not settings.kb_url:
        raise ValueError("VALIDATORS_URL and KB_URL are required for evidence generation")
    response = await http.post(
        f"{settings.validators_url.rstrip('/')}/features",
        json={
            "idea": {"title": idea["title"], "text": idea["text"]},
            "profile": idea["profile"],
        },
        timeout=45.0,
    )
    response.raise_for_status()
    features = response.json()
    if not isinstance(features, dict):
        raise TypeError("Validator /features response must be an object")

    raw_by_dimension = features.get("evidence", {})
    if not isinstance(raw_by_dimension, dict):
        raise TypeError("Validator /features evidence must be an object")
    evidence_by_dimension: dict[str, list[dict[str, Any]]] = {}
    for dimension in DIMENSIONS:
        candidates: list[dict[str, Any]] = []
        raw_candidates = raw_by_dimension.get(dimension, [])
        if not isinstance(raw_candidates, list):
            raise TypeError(f"Validator evidence for {dimension} must be a list")
        for item in raw_candidates:
            if isinstance(item, dict):
                candidates.append({
                    "id": str(item.get("id", "")),
                    "text": str(item.get("text", "")),
                    "source": str(item.get("source", "")),
                    "url": str(item.get("url", "")),
                    "score": float(item.get("score", 0.0)),
                })
            else:
                raise TypeError(f"Validator evidence for {dimension} must contain objects")
        query = f"{dimension} {idea['title']} {idea['text'][:250]}"
        candidates.extend(await _search(http, settings.kb_url, query, 10))
        deduped: dict[str, dict[str, Any]] = {}
        for item in candidates:
            evidence_id = str(item.get("id", ""))
            evidence_text = str(item.get("text", "")).strip()
            if EVIDENCE_ID_PATTERN.fullmatch(evidence_id) and evidence_text:
                deduped.setdefault(evidence_id, {
                    "id": evidence_id,
                    "text": evidence_text,
                    "source": str(item.get("source", "")),
                    "url": str(item.get("url", "")),
                    "score": float(item.get("score", 0.0)),
                })
        evidence = sorted(
            deduped.values(), key=lambda item: (-item["score"], item["id"]),
        )[:5]
        if not evidence:
            raise ValueError(
                f"No real KB evidence found for {idea['title']} / {dimension}",
            )
        evidence_by_dimension[dimension] = evidence
    return features, evidence_by_dimension


def _draft_id(
    idea: dict[str, Any],
    dimension: str,
    augmentation: str,
    evidence: list[dict[str, Any]],
) -> str:
    evidence_ids = sorted({str(item["id"]) for item in evidence})
    key = json.dumps(
        [idea["title"], dimension, augmentation, evidence_ids],
        separators=(",", ":"), ensure_ascii=False,
    )
    return f"ft2_{hashlib.sha1(key.encode(), usedforsecurity=False).hexdigest()[:12]}"


def _save_checkpoint(completed: set[str]) -> None:
    CHECKPOINT_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = CHECKPOINT_PATH.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"completed_ids": sorted(completed)}, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(CHECKPOINT_PATH)


def _load_checkpoint(draft_ids: set[str]) -> set[str]:
    if not CHECKPOINT_PATH.is_file():
        if draft_ids:
            _save_checkpoint(draft_ids)
        return draft_ids
    data = json.loads(CHECKPOINT_PATH.read_text(encoding="utf-8"))
    checkpoint_ids = data.get("completed_ids") if isinstance(data, dict) else None
    if not isinstance(checkpoint_ids, list) or not all(
        isinstance(item, str) for item in checkpoint_ids
    ):
        raise ValueError(f"Invalid dataset checkpoint: {CHECKPOINT_PATH}")
    missing = set(checkpoint_ids) - draft_ids
    if missing:
        raise ValueError(
            f"Checkpoint references drafts missing from the append-only JSONL: "
            f"{sorted(missing)[:5]}",
        )
    if draft_ids != set(checkpoint_ids):
        _save_checkpoint(draft_ids)
    return draft_ids


def _append_draft(draft: dict[str, Any]) -> None:
    DRAFTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with DRAFTS_PATH.open("a", encoding="utf-8") as file:
        file.write(json.dumps(draft, ensure_ascii=False, allow_nan=False) + "\n")
        file.flush()
        os.fsync(file.fileno())


async def _draft_one(
    llm: LLMClient,
    settings: Settings,
    idea: dict[str, Any],
    features: dict[str, Any],
    dimension: str,
    evidence: list[dict[str, Any]],
    augmentation: str,
) -> tuple[dict[str, Any], float]:
    rubric = get_rubric(dimension)
    if rubric is None:
        raise ValueError(f"Rubric not found for dimension {dimension}")
    request = ScoreRequest(
        rubric_id=dimension,
        idea=IdeaInput(title=idea["title"], text=idea["text"]),
        profile=idea["profile"],
        features=features,
        evidence=[
            EvidenceItem(id=item["id"], text=item["text"], source=item["source"])
            for item in evidence
        ],
    )
    messages = _build_messages(rubric, request)
    started = time.monotonic()
    result = await llm.complete(
        messages,
        schema=DraftLabel,
        model=settings.llm_model_large,
        temperature=0.0,
        max_tokens=512,
        agent="finetune_dataset_draft",
    )
    label = result.parsed
    if not isinstance(label, DraftLabel):
        label = DraftLabel.model_validate(label)
    valid_ids = {item["id"] for item in evidence}
    invalid_ids = set(label.evidence_ids) - valid_ids
    if invalid_ids:
        raise ValueError(
            f"Large model cited IDs not in retrieved KB evidence: {sorted(invalid_ids)}",
        )
    if evidence and not label.evidence_ids:
        raise ValueError("Large model did not cite any of the retrieved KB evidence")
    if not evidence and (label.score > 1.0 or label.confidence > 0.4):
        raise ValueError("Evidence-removal draft must be low-score or low-confidence")
    draft = {
        "id": _draft_id(idea, dimension, augmentation, evidence),
        "idea_title": idea["title"],
        "source_title": idea["source_title"],
        "idea_text": idea["text"],
        "idea_source": idea["source"],
        "profile": idea["profile"],
        "profile_goal": idea["profile_goal"],
        "features": features,
        "dimension": dimension,
        "augmentation": augmentation,
        "augmented": augmentation != "none",
        "score": label.score,
        "confidence": label.confidence,
        "reason": label.reason,
        "evidence_ids": list(dict.fromkeys(label.evidence_ids)),
        "evidence": evidence,
        "messages": messages,
        "rubric": rubric,
        "prompt_version": PROMPT_VERSION,
        "model": result.model,
        "n_evidence": len(evidence),
        "checked": False,
    }
    return draft, max((time.monotonic() - started), result.latency_ms / 1000)


async def generate_examples(
    max_ideas: int = 60,
    dry_run: bool = False,
    *,
    settings: Settings | None = None,
    http: httpx.AsyncClient | None = None,
    llm: LLMClient | None = None,
) -> list[dict[str, Any]]:
    current_settings = settings or load_settings()
    fingerprints = load_fingerprints()
    own_http = http is None
    client = http or httpx.AsyncClient()
    try:
        ideas = await collect_ideas(client, current_settings, max_ideas, fingerprints)
        planned = len(ideas) * len(DIMENSIONS) * len(AUGMENTATIONS)
        if dry_run:
            print(f"[DRY RUN] {len(ideas)} disjoint ideas; {planned} labelled drafts planned")
            return []
        if llm is None:
            raise ValueError("An LLMClient is required to draft scorer labels")
        load_rubrics(RUBRICS_DIR)
        existing = load_existing_drafts()
        completed = _load_checkpoint(set(existing))
        created: list[dict[str, Any]] = []
        started = time.monotonic()
        observed_seconds: list[float] = []
        skipped_current = 0
        print(f"Generating {planned} drafts with {current_settings.llm_model_large}")

        for idea_index, idea in enumerate(ideas, start=1):
            features, evidence_by_dimension = await idea_context(client, current_settings, idea)
            for dimension in DIMENSIONS:
                base_evidence = evidence_by_dimension[dimension]
                for augmentation in AUGMENTATIONS:
                    evidence = make_augmented_evidence(base_evidence, augmentation)
                    draft_features = make_augmented_features(features, augmentation)
                    draft_id = _draft_id(idea, dimension, augmentation, evidence)
                    if draft_id in completed:
                        skipped_current += 1
                        continue
                    draft, elapsed = await _draft_one(
                        llm, current_settings, idea, draft_features, dimension, evidence,
                        augmentation,
                    )
                    _append_draft(draft)
                    completed.add(draft_id)
                    created.append(draft)
                    observed_seconds.append(elapsed)
                    _save_checkpoint(completed)
                    if len(observed_seconds) == 1:
                        estimate = elapsed * max(
                            0, planned - len(created) - skipped_current,
                        )
                        print(
                            f"Estimated remaining time: {estimate / 60:.1f} minutes "
                            f"(one measured draft; recalculated as work progresses)",
                        )
                    processed = len(created) + skipped_current
                    if processed % 10 == 0 or processed == planned:
                        average = sum(observed_seconds) / len(observed_seconds)
                        eta = average * max(0, planned - processed)
                        print(
                            f"Progress {processed}/{planned} drafts "
                            f"({len(created)} generated this run); "
                            f"idea {idea_index}/{len(ideas)}; ETA {eta / 60:.1f} min; "
                            f"elapsed {(time.monotonic() - started) / 60:.1f} min",
                        )
        return created
    finally:
        if own_http:
            await client.aclose()


def print_stats(drafts: list[dict[str, Any]]) -> None:
    dimensions = {dimension: 0 for dimension in DIMENSIONS}
    levels = {score: 0 for score in SCORE_LEVELS}
    for draft in drafts:
        dimensions[draft["dimension"]] = dimensions.get(draft["dimension"], 0) + 1
        level = score_level(float(draft["score"]))
        levels[level] = levels.get(level, 0) + 1
    print(f"Total drafts: {len(drafts)}")
    print("By dimension:")
    for dimension, count in dimensions.items():
        print(f"  {dimension}: {count}")
    print("By score level:")
    for level, count in levels.items():
        print(f"  {level:.1f}: {count}")


def score_level(score: float) -> int:
    return max(0, min(5, math.floor(score + 0.5)))


def print_sample(drafts: list[dict[str, Any]], limit: int = 5) -> None:
    print(f"Sample of {min(limit, len(drafts))} drafted examples:")
    for draft in drafts[:limit]:
        sample = {
            "id": draft["id"],
            "idea_title": draft["idea_title"],
            "dimension": draft["dimension"],
            "augmentation": draft["augmentation"],
            "score": draft["score"],
            "confidence": draft["confidence"],
            "evidence_ids": draft["evidence_ids"],
            "model": draft["model"],
        }
        print(json.dumps(sample, ensure_ascii=False))


def check_targets(drafts: list[dict[str, Any]]) -> list[str]:
    problems: list[str] = []
    if len(drafts) < 360:
        problems.append(f"only {len(drafts)} drafts; need at least 360")
    for dimension in DIMENSIONS:
        count = sum(item.get("dimension") == dimension for item in drafts)
        if count < 50:
            problems.append(f"{dimension} has {count}; need at least 50")
    for level in SCORE_LEVELS:
        count = sum(
            score_level(float(item["score"])) == level
            for item in drafts
            if isinstance(item.get("score"), (int, float))
            and math.isfinite(float(item["score"]))
        )
        if count < 10:
            problems.append(f"score level {level:.1f} has {count}; need at least 10")
    return problems


async def _run(args: argparse.Namespace) -> None:
    settings = load_settings()
    async with httpx.AsyncClient() as http, LLMClient(settings, http=http) as llm:
        await generate_examples(
            max_ideas=args.max_ideas,
            dry_run=args.dry_run,
            settings=settings,
            http=http,
            llm=llm,
        )
    if args.dry_run:
        return
    all_drafts = list(load_existing_drafts().values())
    print_stats(all_drafts)
    print_sample(all_drafts)
    problems = check_targets(all_drafts)
    if problems:
        for problem in problems:
            print(f"ACCEPTANCE GAP: {problem}", file=sys.stderr)
        raise SystemExit(1)
    print(f"Saved {len(all_drafts)} real-evidence drafts to {DRAFTS_PATH}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the P27 fine-tuning dataset")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--max-ideas", type=int, default=60)
    args = parser.parse_args()
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
