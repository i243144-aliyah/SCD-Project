"""Validate and split reviewed P27 drafts into chat-format training data."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import random
import re
import shutil
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from ideacommon.config import load_settings

from jobs.evaluation.check_leakage import title_similarity
from services.scorer.src.services.scoring import PROMPT_VERSION

REPO_ROOT = Path(__file__).resolve().parents[2]
DRAFTS_PATH = REPO_ROOT / "data" / "finetune" / "drafts_real.jsonl"
CHECKED_DIR = REPO_ROOT / "data" / "finetune"
FINGERPRINTS_PATH = REPO_ROOT / "eval" / "labelled" / "fingerprints.json"
OUTPUT_DIR = REPO_ROOT / "data" / "finetune"
TRAIN_PATH = OUTPUT_DIR / "train.jsonl"
VAL_PATH = OUTPUT_DIR / "val.jsonl"
TEST_PATH = OUTPUT_DIR / "test.jsonl"
README_PATH = OUTPUT_DIR / "README.md"

DIMENSIONS = [
    "demand_pain", "competition", "differentiation",
    "feasibility", "risk", "learning",
]
MIN_TOTAL = 300
MIN_CHECKED = 60
EVIDENCE_ID_PATTERN = re.compile(r"^card_[0-9a-f]{8}#c[0-9]+$")


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    items: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            item = json.loads(line)
            if not isinstance(item, dict):
                raise TypeError(f"Expected a JSON object at {path}:{line_number}")
            items.append(item)
    return items


def load_checked() -> dict[str, dict[str, Any]]:
    checked: dict[str, dict[str, Any]] = {}
    for path in CHECKED_DIR.glob("checked_*.jsonl"):
        for item in load_jsonl(path):
            if item.get("action") != "reject" and item.get("checked") is True:
                checked[str(item["id"])] = item
    return checked


def load_fingerprints() -> list[str]:
    if not FINGERPRINTS_PATH.is_file():
        raise FileNotFoundError(f"Evaluation fingerprints are required: {FINGERPRINTS_PATH}")
    raw = json.loads(FINGERPRINTS_PATH.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError("Evaluation fingerprints must be a non-empty JSON list")
    titles = [
        str(item["title_normalized"])
        for item in raw
        if isinstance(item, dict) and item.get("title_normalized")
    ]
    if not titles:
        raise ValueError("Evaluation fingerprints contain no normalized titles")
    return titles


def validate_drafts(
    drafts: list[dict[str, Any]],
    checked: dict[str, dict[str, Any]],
    fingerprints: list[str],
    known_evidence_ids: set[str] | None = None,
    required_model: str | None = None,
) -> tuple[list[str], list[dict[str, Any]]]:
    errors: list[str] = []
    usable: list[dict[str, Any]] = []
    rejected_ids = {
        str(item["id"])
        for path in CHECKED_DIR.glob("checked_*.jsonl")
        for item in load_jsonl(path)
        if item.get("action") == "reject"
    }
    seen_ids: set[str] = set()

    for draft in drafts:
        draft_id = str(draft.get("id", "?"))
        if draft_id in rejected_ids:
            continue
        if draft_id in seen_ids:
            errors.append(f"DUPLICATE DRAFT ID: {draft_id}")
            continue
        seen_ids.add(draft_id)
        review = checked.get(draft_id)
        if review and review.get("action") == "edit":
            draft = dict(draft)
            for field in ("score", "confidence"):
                if field in review:
                    draft[field] = review[field]
        if (
            not isinstance(draft.get("idea_title"), str)
            or not draft["idea_title"].strip()
            or not isinstance(draft.get("idea_text"), str)
            or not draft["idea_text"].strip()
        ):
            errors.append(f"MISSING IDEA CONTENT: {draft_id}")
            continue
        source_title = str(draft.get("source_title", draft.get("idea_title", "")))
        if title_similarity(source_title, fingerprints) >= 0.9:
            errors.append(f"LEAKAGE: {draft_id} ({source_title})")
            continue
        if draft.get("dimension") not in DIMENSIONS:
            errors.append(f"INVALID DIMENSION: {draft_id} has {draft.get('dimension')}")
            continue

        score = draft.get("score")
        confidence = draft.get("confidence")
        if (
            not isinstance(score, (int, float))
            or isinstance(score, bool)
            or not math.isfinite(score)
            or not 0 <= score <= 5
        ):
            errors.append(f"INVALID SCORE: {draft_id} has score={score}")
            continue
        if (
            not isinstance(confidence, (int, float))
            or isinstance(confidence, bool)
            or not math.isfinite(confidence)
            or not 0 <= confidence <= 1
        ):
            errors.append(f"INVALID CONFIDENCE: {draft_id} has confidence={confidence}")
            continue
        if draft.get("idea_source") not in {"kb", "ideation"}:
            errors.append(f"INVALID IDEA SOURCE: {draft_id}")
            continue
        if required_model and draft.get("model") != required_model:
            errors.append(
                f"INVALID DRAFT MODEL: {draft_id} used {draft.get('model')!r}; "
                f"expected {required_model!r}",
            )
            continue
        if draft.get("prompt_version") != PROMPT_VERSION:
            errors.append(
                f"INVALID PROMPT VERSION: {draft_id} used "
                f"{draft.get('prompt_version')!r}; expected {PROMPT_VERSION!r}",
            )
            continue

        evidence = draft.get("evidence")
        evidence_ids = draft.get("evidence_ids")
        if (
            not isinstance(evidence, list)
            or not isinstance(evidence_ids, list)
            or not isinstance(draft.get("features"), dict)
        ):
            errors.append(f"INVALID EVIDENCE: {draft_id} has no evidence records")
            continue
        retrieved_ids = {
            str(item.get("id", ""))
            for item in evidence
            if isinstance(item, dict) and item.get("text")
        }
        malformed = [
            str(evidence_id) for evidence_id in evidence_ids
            if not isinstance(evidence_id, str)
            or not EVIDENCE_ID_PATTERN.fullmatch(evidence_id)
        ]
        malformed.extend(
            str(item.get("id", "")) if isinstance(item, dict) else repr(item)
            for item in evidence
            if not isinstance(item, dict)
            or not EVIDENCE_ID_PATTERN.fullmatch(str(item.get("id", "")))
        )
        if malformed:
            errors.append(f"INVALID EVIDENCE ID: {draft_id}: {malformed}")
            continue
        if not set(evidence_ids).issubset(retrieved_ids):
            errors.append(f"UNCITED EVIDENCE: {draft_id} cites unprovided IDs")
            continue
        if known_evidence_ids is not None:
            missing = (set(evidence_ids) | retrieved_ids) - known_evidence_ids
            if missing:
                errors.append(f"UNKNOWN KB EVIDENCE: {draft_id}: {sorted(missing)}")
                continue
        if not evidence_ids and draft.get("augmentation") != "remove":
            errors.append(f"MISSING EVIDENCE: {draft_id} is not an evidence-removal example")
            continue
        if evidence and not evidence_ids:
            errors.append(f"UNCITED EVIDENCE: {draft_id} has evidence but no model citations")
            continue

        messages = draft.get("messages")
        if (
            not isinstance(messages, list)
            or len(messages) != 2
            or not all(isinstance(message, dict) for message in messages)
            or [message.get("role") for message in messages] != ["system", "user"]
            or not all(isinstance(message.get("content"), str) for message in messages)
        ):
            errors.append(f"INVALID INFERENCE PROMPT: {draft_id}")
            continue
        if PROMPT_VERSION not in messages[0]["content"]:
            errors.append(f"STALE INFERENCE PROMPT: {draft_id}")
            continue
        if (
            not isinstance(draft.get("rubric"), dict)
            or not isinstance(draft["rubric"].get("anchors"), dict)
            or not draft["rubric"]["anchors"]
        ):
            errors.append(f"MISSING RUBRIC ANCHORS: {draft_id}")
            continue
        usable.append(draft)

    n_checked = sum(1 for draft in usable if draft["id"] in checked)
    if len(usable) < MIN_TOTAL:
        errors.append(f"INSUFFICIENT: {len(usable)} usable drafts, need >= {MIN_TOTAL}")
    if n_checked < MIN_CHECKED:
        errors.append(f"INSUFFICIENT CHECKS: {n_checked} checked, need >= {MIN_CHECKED}")
    return errors, usable


def split_by_idea(
    usable: list[dict[str, Any]],
    checked: dict[str, dict[str, Any]],
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    by_idea: dict[str, list[dict[str, Any]]] = {}
    for draft in usable:
        by_idea.setdefault(str(draft["idea_title"]), []).append(draft)

    ideas = sorted(by_idea)
    random.Random(42).shuffle(ideas)
    checked_ideas = {
        str(draft["idea_title"])
        for draft in usable
        if draft["id"] in checked
    }
    test_target = max(1, int(len(ideas) * (1 - train_ratio - val_ratio)))
    test_ideas = [idea for idea in ideas if idea in checked_ideas][:test_target]
    if not test_ideas:
        raise ValueError("No checked ideas available to create the test split")
    remaining = [idea for idea in ideas if idea not in test_ideas]
    val_target = max(1, int(len(ideas) * val_ratio))
    val_ideas = remaining[:val_target]
    train_ideas = remaining[val_target:]

    train = [draft for idea in train_ideas for draft in by_idea[idea]]
    val = [draft for idea in val_ideas for draft in by_idea[idea]]
    test = [
        draft for idea in test_ideas for draft in by_idea[idea]
        if draft["id"] in checked
    ]
    split_ideas = [set(train_ideas), set(val_ideas), set(test_ideas)]
    if any(split_ideas[i] & split_ideas[j] for i in range(3) for j in range(i + 1, 3)):
        raise AssertionError("An idea appears in more than one split")
    if not all(draft["id"] in checked for draft in test):
        raise AssertionError("Test split contains an unchecked example")
    return train, val, test


def to_chat_format(draft: dict[str, Any]) -> dict[str, Any]:
    messages = draft.get("messages")
    if not isinstance(messages, list) or len(messages) != 2:
        raise ValueError(f"Draft {draft.get('id', '?')} has no inference prompt")
    assistant = json.dumps({
        "score": draft["score"],
        "confidence": draft["confidence"],
        "evidence_ids": draft["evidence_ids"],
        "reason": draft.get("reason", ""),
    }, ensure_ascii=False, allow_nan=False)
    return {"messages": [*messages, {"role": "assistant", "content": assistant}]}


def write_split(items: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        for item in items:
            file.write(json.dumps(to_chat_format(item), ensure_ascii=False) + "\n")


def write_readme(
    train: list[dict[str, Any]],
    val: list[dict[str, Any]],
    test: list[dict[str, Any]],
) -> None:
    all_items = train + val + test
    by_dim = {
        dimension: sum(item["dimension"] == dimension for item in all_items)
        for dimension in DIMENSIONS
    }
    by_level: dict[int, int] = {}
    for item in all_items:
        level = max(0, min(5, math.floor(float(item["score"]) + 0.5)))
        by_level[level] = by_level.get(level, 0) + 1
    lines = [
        "# Fine-tuning Dataset",
        "",
        "Generated from KB search, validator features, and ideation service results.",
        "Draft scores use the configured large model and the scorer inference prompt.",
        "Evidence IDs are validated against the KB before finalization.",
        "",
        "## Counts",
        f"- Train: {len(train)}",
        f"- Val: {len(val)}",
        f"- Test (checked examples only): {len(test)}",
        f"- Total: {len(all_items)}",
        "",
        "## By dimension",
        *(f"- {dimension}: {count}" for dimension, count in by_dim.items()),
        "",
        "## By score level",
        *(f"- {level:.1f}: {count}" for level, count in sorted(by_level.items())),
    ]
    README_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


async def _validated_evidence_ids(ids: list[str], kb_url: str) -> set[str]:
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{kb_url.rstrip('/')}/evidence/validate",
            json={"ids": ids},
            timeout=30.0,
        )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("valid_ids"), list):
        raise TypeError("KB returned an invalid evidence-validation response")
    valid = {str(item) for item in payload["valid_ids"]}
    if not valid.issubset(ids):
        raise ValueError("KB evidence validation returned IDs that were not requested")
    return valid


def _backup_outputs() -> None:
    existing = [path for path in (TRAIN_PATH, VAL_PATH, TEST_PATH, README_PATH) if path.exists()]
    if not existing:
        return
    backup_dir = OUTPUT_DIR / "previous" / uuid4().hex[:8]
    backup_dir.mkdir(parents=True, exist_ok=True)
    for path in existing:
        backup = backup_dir / path.name
        if backup.exists():
            raise FileExistsError(f"Refusing to overwrite existing backup: {backup}")
        shutil.copy2(path, backup)
    print(f"Preserved previous dataset outputs in {backup_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Finalize the P27 fine-tuning dataset")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    drafts = load_jsonl(DRAFTS_PATH)
    if not drafts:
        print(f"No real drafts found at {DRAFTS_PATH}", file=sys.stderr)
        raise SystemExit(1)
    checked = load_checked()
    fingerprints = load_fingerprints()
    print(
        f"Loaded {len(drafts)} drafts, {len(checked)} checked records, "
        f"{len(fingerprints)} evaluation fingerprints",
    )

    known_ids: set[str] | None = None
    settings = load_settings()
    if not args.dry_run:
        if not settings.kb_url:
            raise ValueError("KB_URL is required for evidence-ID validation")
        cited_ids: set[str] = set()
        for draft in drafts:
            ids = draft.get("evidence_ids", [])
            evidence = draft.get("evidence", [])
            if isinstance(ids, list):
                cited_ids.update(item for item in ids if isinstance(item, str) and item)
            if isinstance(evidence, list):
                cited_ids.update(
                    item["id"] for item in evidence
                    if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"]
                )
        known_ids = asyncio.run(_validated_evidence_ids(sorted(cited_ids), settings.kb_url))

    errors, usable = validate_drafts(
        drafts,
        checked,
        fingerprints,
        known_evidence_ids=known_ids,
        required_model=settings.llm_model_large,
    )
    if errors:
        print("\nValidation issues:")
        for error in errors:
            print(f"  - {error}")

    if args.dry_run:
        n_checked = sum(1 for item in usable if item["id"] in checked)
        print(f"\n[DRY RUN] {len(usable)} structurally usable drafts")
        print(f"[DRY RUN] {n_checked} checked; need >= {MIN_CHECKED}")
        print("[DRY RUN] Evidence IDs were not queried against the live KB")
        if errors:
            print("[DRY RUN] Full finalization is not yet accepted")
        else:
            print("[DRY RUN] Structural checks passed, but dry-run never accepts finalization")
        raise SystemExit(1)

    if errors:
        print("\nBlocking validation errors found; dataset was not written.", file=sys.stderr)
        raise SystemExit(1)

    train, val, test = split_by_idea(usable, checked)
    if len(train) + len(val) + len(test) < MIN_TOTAL:
        raise ValueError("Fewer than 300 examples remain after checked-only test splitting")
    _backup_outputs()
    write_split(train, TRAIN_PATH)
    write_split(val, VAL_PATH)
    write_split(test, TEST_PATH)
    write_readme(train, val, test)

    print("\nWritten:")
    print(f"  train: {len(train)} -> {TRAIN_PATH}")
    print(f"  val:   {len(val)} -> {VAL_PATH}")
    print(f"  test:  {len(test)} -> {TEST_PATH}")
    print(f"  readme: {README_PATH}")


if __name__ == "__main__":
    main()
