"""Merge two label files, compute agreement/kappa, resolve disagreements (P26).

Usage:
    python -m jobs.evaluation.resolve_labels
    python -m jobs.evaluation.resolve_labels --resolve-file resolve.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO_ROOT / "eval" / "labelled"
FINAL_PATH = EVAL_DIR / "final.jsonl"
VERDICTS = ["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    items = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def find_label_files() -> list[Path]:
    return sorted(EVAL_DIR.glob("labels_*.jsonl"))


def compute_kappa(labels_a: dict[str, str], labels_b: dict[str, str]) -> dict[str, Any]:
    shared_ids = set(labels_a.keys()) & set(labels_b.keys())
    if not shared_ids:
        return {"agreement": 0.0, "kappa": 0.0, "n": 0}

    agree = sum(1 for i in shared_ids if labels_a[i] == labels_b[i])
    n = len(shared_ids)
    po = agree / n

    counts_a: dict[str, int] = {}
    counts_b: dict[str, int] = {}
    for i in shared_ids:
        counts_a[labels_a[i]] = counts_a.get(labels_a[i], 0) + 1
        counts_b[labels_b[i]] = counts_b.get(labels_b[i], 0) + 1

    pe = sum(
        (counts_a.get(v, 0) / n) * (counts_b.get(v, 0) / n)
        for v in VERDICTS
    )

    kappa = (po - pe) / (1 - pe) if pe < 1.0 else 1.0 if po == 1.0 else 0.0

    return {"agreement": po, "kappa": kappa, "n": n}


def find_disagreements(
    labels_a: dict[str, str],
    labels_b: dict[str, str],
    name_a: str,
    name_b: str,
) -> list[dict[str, str]]:
    shared = set(labels_a.keys()) & set(labels_b.keys())
    disagreements = []
    for i in sorted(shared):
        if labels_a[i] != labels_b[i]:
            disagreements.append({
                "id": i,
                name_a: labels_a[i],
                name_b: labels_b[i],
            })
    return disagreements


def interactive_resolve(disagreements: list[dict[str, str]], names: list[str]) -> list[dict[str, Any]]:
    resolved = []
    for d in disagreements:
        print(f"\n--- {d['id']} ---")
        print(f"  {names[0]}: {d[names[0]]}")
        print(f"  {names[1]}: {d[names[1]]}")
        while True:
            choice = input(f"  Resolve as (GO/PIVOT/NO-GO/INSUFFICIENT_EVIDENCE) or skip: ").strip()
            if choice in VERDICTS:
                resolved.append({
                    "id": d["id"],
                    "label": choice,
                    "resolved_by": "consensus",
                    "note": f"{names[0]}={d[names[0]]}, {names[1]}={d[names[1]]}",
                })
                break
            elif choice.lower() == "skip":
                break
            print("  Invalid choice.")
    return resolved


def merge_and_write(
    labels_a: dict[str, str],
    labels_b: dict[str, str],
    name_a: str,
    name_b: str,
    resolutions: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    shared = set(labels_a.keys()) & set(labels_b.keys())
    final: list[dict[str, Any]] = []

    for i in sorted(shared):
        if labels_a[i] == labels_b[i]:
            final.append({
                "id": i,
                "label": labels_a[i],
                "labelled_by": f"{name_a},{name_b}",
                "resolved_by": "agreement",
            })
        elif i in resolutions:
            r = resolutions[i]
            final.append({
                "id": i,
                "label": r["label"],
                "labelled_by": f"{name_a},{name_b}",
                "resolved_by": r.get("resolved_by", "consensus"),
                "note": r.get("note", ""),
            })

    return final


def check_requirements(final: list[dict[str, Any]]) -> bool:
    if len(final) < 30:
        print(f"ERROR: only {len(final)} resolved ideas, need >= 30", file=sys.stderr)
        return False

    by_class: dict[str, int] = {}
    for item in final:
        by_class[item["label"]] = by_class.get(item["label"], 0) + 1

    ok = True
    for v in VERDICTS:
        count = by_class.get(v, 0)
        if count < 5:
            print(f"WARNING: {v} has only {count} items, need >= 5", file=sys.stderr)
            ok = False

    print(f"Resolved: {len(final)} items")
    print(f"By class: {json.dumps(by_class, indent=2)}")
    return ok


def main() -> None:
    parser = argparse.ArgumentParser(description="Resolve labels")
    parser.add_argument("--resolve-file", type=Path, help="Pre-made resolutions JSONL")
    args = parser.parse_args()

    files = find_label_files()
    if len(files) < 2:
        print("Need at least 2 label files in eval/labelled/", file=sys.stderr)
        sys.exit(1)

    name_a = files[0].stem.replace("labels_", "")
    name_b = files[1].stem.replace("labels_", "")

    raw_a = {r["id"]: r["label"] for r in load_jsonl(files[0])}
    raw_b = {r["id"]: r["label"] for r in load_jsonl(files[1])}

    stats = compute_kappa(raw_a, raw_b)
    print(f"Agreement: {stats['agreement']:.2%} ({stats['n']} shared)")
    print(f"Cohen's kappa: {stats['kappa']:.3f}")

    disagreements = find_disagreements(raw_a, raw_b, name_a, name_b)
    print(f"Disagreements: {len(disagreements)}")

    resolutions: dict[str, dict[str, Any]] = {}
    if args.resolve_file and args.resolve_file.exists():
        for r in load_jsonl(args.resolve_file):
            resolutions[r["id"]] = r
    elif disagreements:
        resolved_list = interactive_resolve(disagreements, [name_a, name_b])
        for r in resolved_list:
            resolutions[r["id"]] = r

    final = merge_and_write(raw_a, raw_b, name_a, name_b, resolutions)
    check_requirements(final)

    FINAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with FINAL_PATH.open("w") as f:
        for item in final:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    print(f"Written {len(final)} resolved items -> {FINAL_PATH}")


if __name__ == "__main__":
    main()
