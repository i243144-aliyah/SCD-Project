"""Evaluate scorer models — base vs fine-tuned vs large (P28).

Usage:
    python -m jobs.finetune.evaluate [--test-file path] [--skip-finetuned] [--skip-large]
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from services.scorer.src.services.scoring import PROMPT_VERSION

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_PATH = REPO_ROOT / "data" / "finetune" / "test.jsonl"
RESULTS_DIR = REPO_ROOT / "eval" / "results"
COMPARE_PATH = RESULTS_DIR / "finetune-compare.json"
CASE_STUDY_PATH = RESULTS_DIR / "finetune-case-study.md"
GGUF_PATH = REPO_ROOT / "models" / "scorer-lora-v1.gguf"

OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
MODEL_BASE = "qwen2.5:1.5b-instruct"
MODEL_LARGE = "qwen2.5:7b-instruct"


def load_test_set(path: Path) -> list[dict[str, Any]]:
    items = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    for index, item in enumerate(items, start=1):
        messages = item.get("messages")
        if (
            not isinstance(messages, list)
            or not messages
            or not isinstance(messages[0], dict)
            or PROMPT_VERSION not in str(messages[0].get("content", ""))
        ):
            raise ValueError(
                f"Test example {index} does not use the current prompt {PROMPT_VERSION}",
            )
    return items


def extract_gold(item: dict[str, Any]) -> dict[str, Any]:
    assistant_msg = item["messages"][-1]["content"]
    return json.loads(assistant_msg)


def extract_prompt(item: dict[str, Any]) -> list[dict[str, str]]:
    return item["messages"][:-1]


def call_ollama(model: str, messages: list[dict[str, str]]) -> tuple[str, float]:
    start = time.time()
    try:
        resp = httpx.post(
            f"{OLLAMA_BASE_URL}/api/chat",
            json={"model": model, "messages": messages, "stream": False,
                  "options": {"temperature": 0, "seed": 42}},
            timeout=120,
        )
        resp.raise_for_status()
        content = resp.json()["message"]["content"]
        latency = time.time() - start
        return content, latency
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as e:
        return f'{{"error": "{e}"}}', time.time() - start


def call_llama_cpp(gguf_path: str, messages: list[dict[str, str]]) -> tuple[str, float]:
    try:
        from llama_cpp import Llama
    except ImportError:
        return '{"error": "llama-cpp-python not installed"}', 0.0

    start = time.time()
    try:
        llm = Llama(model_path=gguf_path, n_ctx=2048, verbose=False)
        prompt = "\n".join(f"{m['role']}: {m['content']}" for m in messages)
        prompt += "\nassistant: "
        result = llm(prompt, max_tokens=512, temperature=0)
        content = result["choices"][0]["text"]
        latency = time.time() - start
        return content, latency
    except (OSError, RuntimeError, KeyError, TypeError, ValueError) as e:
        return f'{{"error": "{e}"}}', time.time() - start


def parse_response(text: str) -> dict[str, Any] | None:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = [line for line in lines if not line.startswith("```")]
        text = "\n".join(lines)
    try:
        data = json.loads(text)
        return data
    except (json.JSONDecodeError, ValueError):
        return None


def compute_metrics(
    predictions: list[dict[str, Any] | None],
    golds: list[dict[str, Any]],
    latencies: list[float],
) -> dict[str, Any]:
    valid_json = sum(1 for p in predictions if p is not None)
    json_rate = valid_json / len(predictions) if predictions else 0

    errors = []
    within_1 = 0
    for pred, gold in zip(predictions, golds):
        if pred is None:
            continue
        pred_score = pred.get("score")
        gold_score = gold.get("score")
        if isinstance(pred_score, (int, float)) and isinstance(gold_score, (int, float)):
            err = abs(pred_score - gold_score)
            errors.append(err)
            if err <= 1.0:
                within_1 += 1

    mae = statistics.mean(errors) if errors else float("inf")
    within_1_rate = within_1 / len(errors) if errors else 0

    valid_evidence = 0
    for pred, gold in zip(predictions, golds):
        if pred is None:
            continue
        pred_ids = set(pred.get("evidence_ids", []))
        gold_ids = set(gold.get("evidence_ids", []))
        if pred_ids and pred_ids <= gold_ids:
            valid_evidence += 1
    evidence_rate = valid_evidence / valid_json if valid_json else 0

    mean_latency = statistics.mean(latencies) if latencies else 0

    return {
        "n": len(predictions),
        "valid_json_rate": round(json_rate, 3),
        "mae": round(mae, 3),
        "within_1_rate": round(within_1_rate, 3),
        "valid_evidence_rate": round(evidence_rate, 3),
        "mean_latency_s": round(mean_latency, 3),
    }


def evaluate_model(
    name: str,
    test_items: list[dict[str, Any]],
    call_fn,
) -> tuple[dict[str, Any], list[dict[str, Any] | None]]:
    golds = [extract_gold(item) for item in test_items]
    predictions: list[dict[str, Any] | None] = []
    latencies: list[float] = []

    for i, item in enumerate(test_items):
        prompt = extract_prompt(item)
        raw, latency = call_fn(prompt)
        parsed = parse_response(raw)
        predictions.append(parsed)
        latencies.append(latency)
        if (i + 1) % 5 == 0:
            print(f"  {name}: {i + 1}/{len(test_items)}")

    metrics = compute_metrics(predictions, golds, latencies)
    return metrics, predictions


def find_worst_case(
    base_preds: list[dict[str, Any] | None],
    ft_preds: list[dict[str, Any] | None],
    golds: list[dict[str, Any]],
    test_items: list[dict[str, Any]],
) -> dict[str, Any] | None:
    worst = None
    worst_delta = -float("inf")

    for i, (bp, fp, gold) in enumerate(zip(base_preds, ft_preds, golds)):
        if bp is None or fp is None:
            continue
        gold_score = gold.get("score", 0)
        base_err = abs(bp.get("score", 0) - gold_score)
        ft_err = abs(fp.get("score", 0) - gold_score)
        delta = ft_err - base_err
        if delta > worst_delta:
            worst_delta = delta
            worst = {
                "index": i,
                "gold_score": gold_score,
                "base_score": bp.get("score"),
                "ft_score": fp.get("score"),
                "base_error": round(base_err, 2),
                "ft_error": round(ft_err, 2),
                "error_increase": round(delta, 2),
                "dimension": _extract_dimension(test_items[i]),
            }

    return worst


def _extract_dimension(item: dict[str, Any]) -> str:
    user_msg = item["messages"][1]["content"] if len(item["messages"]) > 1 else ""
    for dim in ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]:
        if dim in user_msg:
            return dim
    return "unknown"


def write_case_study(worst: dict[str, Any] | None) -> None:
    CASE_STUDY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if worst is None:
        CASE_STUDY_PATH.write_text(
            "# Fine-tuning Case Study\n\n"
            "No cases found where fine-tuning hurt performance.\n"
        )
        return

    CASE_STUDY_PATH.write_text(
        "# Fine-tuning Case Study\n\n"
        "## Where fine-tuning helped least\n\n"
        f"- **Dimension:** {worst['dimension']}\n"
        f"- **Gold score:** {worst['gold_score']}\n"
        f"- **Base model score:** {worst['base_score']} (error: {worst['base_error']})\n"
        f"- **Fine-tuned score:** {worst['ft_score']} (error: {worst['ft_error']})\n"
        f"- **Error increase:** {worst['error_increase']}\n\n"
        "## Analysis\n\n"
        f"On test example {worst['index']}, the fine-tuned model's error was "
        f"{worst['error_increase']:.2f} points worse than the base model. "
        f"The base model predicted {worst['base_score']:.1f} while the fine-tuned model "
        f"predicted {worst['ft_score']:.1f} against a gold score of {worst['gold_score']:.1f}. "
        f"This occurred on the {worst['dimension']} dimension. "
        "This may indicate that the training data for this dimension or score range "
        "contained noisy labels, or that the model overfitted to patterns in the "
        "augmented training examples that do not generalize.\n"
    )


def print_comparison_table(results: dict[str, dict[str, Any]]) -> None:
    header = f"| {'Model':<20} | {'JSON%':>6} | {'MAE':>6} | {'±1':>6} | {'Evid%':>6} | {'Latency':>8} |"
    sep = f"|{'-'*22}|{'-'*8}|{'-'*8}|{'-'*8}|{'-'*8}|{'-'*10}|"
    print("\n## Model Comparison\n")
    print(header)
    print(sep)
    for name, m in results.items():
        print(f"| {name:<20} | {m['valid_json_rate']:>5.1%} | {m['mae']:>6.3f} | {m['within_1_rate']:>5.1%} | {m['valid_evidence_rate']:>5.1%} | {m['mean_latency_s']:>7.3f}s |")


def ensure_ollama_model(model: str) -> bool:
    try:
        resp = httpx.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=10)
        if resp.status_code == 200:
            models = [m["name"] for m in resp.json().get("models", [])]
            if model in models or any(model in m for m in models):
                return True
            print(f"Pulling {model}...")
            pull = httpx.post(
                f"{OLLAMA_BASE_URL}/api/pull",
                json={"name": model, "stream": False},
                timeout=600,
            )
            return pull.status_code == 200
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as e:
        print(f"Cannot reach Ollama: {e}")
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate scorer models")
    parser.add_argument("--test-file", type=Path, default=TEST_PATH)
    parser.add_argument("--skip-finetuned", action="store_true")
    parser.add_argument("--skip-large", action="store_true")
    parser.add_argument("--max-items", type=int, default=0, help="Limit test items (0=all)")
    args = parser.parse_args()

    if not args.test_file.exists():
        print(f"Test file not found: {args.test_file}", file=sys.stderr)
        sys.exit(1)

    test_items = load_test_set(args.test_file)
    if args.max_items > 0:
        test_items = test_items[:args.max_items]
    print(f"Loaded {len(test_items)} test items")
    print(f"Prompt version: {PROMPT_VERSION}")

    results: dict[str, dict[str, Any]] = {}
    all_preds: dict[str, list[dict[str, Any] | None]] = {}

    # Base model
    print(f"\nEvaluating {MODEL_BASE}...")
    if ensure_ollama_model(MODEL_BASE):
        m, preds = evaluate_model(MODEL_BASE, test_items, lambda msgs: call_ollama(MODEL_BASE, msgs))
        results[MODEL_BASE] = m
        all_preds[MODEL_BASE] = preds
    else:
        print(f"  Skipping {MODEL_BASE} (not available)")

    # Fine-tuned
    if not args.skip_finetuned:
        if GGUF_PATH.exists():
            print(f"\nEvaluating fine-tuned ({GGUF_PATH.name})...")
            m, preds = evaluate_model("fine-tuned", test_items,
                lambda msgs: call_llama_cpp(str(GGUF_PATH), msgs))
            results["fine-tuned"] = m
            all_preds["fine-tuned"] = preds
        else:
            print(f"\n  Skipping fine-tuned (GGUF not found at {GGUF_PATH})")

    # Large model
    if not args.skip_large:
        print(f"\nEvaluating {MODEL_LARGE}...")
        if ensure_ollama_model(MODEL_LARGE):
            m, preds = evaluate_model(MODEL_LARGE, test_items, lambda msgs: call_ollama(MODEL_LARGE, msgs))
            results[MODEL_LARGE] = m
            all_preds[MODEL_LARGE] = preds
        else:
            print(f"  Skipping {MODEL_LARGE} (not available)")

    # Print comparison
    if results:
        print_comparison_table(results)

    # Save results
    for metrics in results.values():
        metrics["prompt_version"] = PROMPT_VERSION
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with COMPARE_PATH.open("w") as f:
        json.dump(results, f, indent=2)
    print(f"\nResults saved -> {COMPARE_PATH}")

    # Case study
    golds = [extract_gold(item) for item in test_items]
    base_preds = all_preds.get(MODEL_BASE)
    ft_preds = all_preds.get("fine-tuned")
    if base_preds and ft_preds:
        worst = find_worst_case(base_preds, ft_preds, golds, test_items)
        write_case_study(worst)
        print(f"Case study saved -> {CASE_STUDY_PATH}")
    else:
        write_case_study(None)
        print("Case study: insufficient data (need both base and fine-tuned)")


if __name__ == "__main__":
    main()
