"""Pure verdict calculation over validated input and configuration."""

from collections import Counter
from collections.abc import Iterator
from math import fsum, isclose
from typing import cast

from ideacommon.schemas import (
    Dimension,
    DimensionScore,
    GateInputs,
    GateName,
    Gates,
    Goal,
    GoChange,
    Sensitivity,
    SensitivityFlip,
    Stability,
    Thresholds,
    Verdict,
    VerdictLabel,
    VerdictRequest,
    VerdictVersions,
)
from pydantic import JsonValue

from .config import VerdictConfig

EPSILON = 1e-9
FLOOR_DIMENSIONS = tuple(dimension for dimension in Dimension if dimension != Dimension.LEARNING)


def below(value: float, limit: float) -> bool:
    return value < limit - EPSILON


def weighted_score(scores: dict[Dimension, float], weights: dict[Dimension, float]) -> float:
    return fsum(weights[dimension] * scores[dimension] for dimension in Dimension) / 5


def classify(
    scores: dict[Dimension, float], total: float, thresholds: Thresholds,
) -> VerdictLabel:
    if below(total, thresholds.T_no):
        return VerdictLabel.NO_GO
    if below(total, thresholds.T_go) or any(
        below(scores[dimension], thresholds.floor) for dimension in FLOOR_DIMENSIONS
    ):
        return VerdictLabel.PIVOT
    return VerdictLabel.GO


def adjusted_scores(request: VerdictRequest, config: VerdictConfig) -> list[DimensionScore]:
    counts = Counter(item.dimension for item in request.accepted_objections)
    by_dimension = {score.dimension: score for score in request.scores}
    adjusted: list[DimensionScore] = []
    for dimension in Dimension:
        score = by_dimension[dimension]
        count = counts[dimension]
        deduction = min(config.challenge.score * count, config.challenge.cap)
        adjusted.append(score.model_copy(update={
            "score": None if score.score is None else max(0.0, score.score - deduction),
            "confidence": max(0.0, score.confidence - config.challenge.confidence * count),
        }))
    return adjusted


def gate_checks(
    inputs: GateInputs, differentiation: float | None, config: VerdictConfig,
) -> Iterator[tuple[GateName, bool, dict[str, JsonValue]]]:
    params = config.gates
    yield "evidence", (
        inputs.n_sources >= params.min_sources and inputs.n_platforms >= params.min_platforms
    ), {
        "n_sources": inputs.n_sources, "min_sources": params.min_sources,
        "n_platforms": inputs.n_platforms, "min_platforms": params.min_platforms,
    }
    gap = max(0.0, inputs.estimated_hours - inputs.available_hours)
    yield "feasibility", not below(0, gap), {
        "estimated_hours": inputs.estimated_hours, "available_hours": inputs.available_hours,
        "hours_gap": gap,
    }
    yield "risk", not inputs.blockers, {"blockers": list(inputs.blockers)}
    threshold = params.differentiation_for_duplicate
    # Missing differentiation is handled explicitly by the abstention check.
    yield "duplicate", (
        not inputs.duplicate.flag or differentiation is None or not below(differentiation, threshold)
    ), {
        "flag": inputs.duplicate.flag, "product": inputs.duplicate.product,
        "differentiation": differentiation, "minimum_differentiation": threshold,
    }


def overall_confidence(scores: list[DimensionScore], sources: int, config: VerdictConfig) -> float:
    formula = config.confidence
    mean = fsum(score.confidence for score in scores) / len(scores)
    return min(1.0, formula.mean * mean + formula.evidence * min(1.0, sources / formula.divisor))


def sensitivity_inputs(
    scores: dict[Dimension, float], weights: dict[Dimension, float],
    least_confident: Dimension, pct: float,
) -> Iterator[tuple[Dimension, float, dict[Dimension, float], dict[Dimension, float]]]:
    for dimension in Dimension:
        weight = weights[dimension]
        for adjustment in (pct / 100, -pct / 100):
            changed = min(100.0, weight * (1 + adjustment))
            remaining = 100 - changed
            others = fsum(weights[key] for key in Dimension if key != dimension)
            # A 100%-weight dimension has no existing proportions to preserve.
            varied = {
                key: changed if key == dimension else (
                    remaining * (weights[key] / others) if others else remaining / 5
                )
                for key in Dimension
            }
            yield dimension, adjustment, scores, varied
    for delta in (1.0, -1.0):
        changed_score = min(5.0, max(0.0, scores[least_confident] + delta))
        yield least_confident, delta, scores | {least_confident: changed_score}, weights


def sensitivity(
    scores: dict[Dimension, float], weights: dict[Dimension, float],
    least_confident: Dimension, verdict: VerdictLabel, config: VerdictConfig,
) -> Sensitivity:
    flips: list[SensitivityFlip] = []
    runs = 0
    for dimension, adjustment, varied_scores, varied_weights in sensitivity_inputs(
        scores, weights, least_confident, config.sensitivity_pct,
    ):
        runs += 1
        label = classify(varied_scores, weighted_score(varied_scores, varied_weights), config.thresholds)
        if label != verdict:
            flips.append(SensitivityFlip(
                dimension=dimension, adjustment=adjustment, verdict=label,
                kind="weight" if runs <= 12 else "score",
            ))
    return Sensitivity(runs=runs, flipped=len(flips), flips=flips)


def score_candidates(
    scores: dict[Dimension, float], weights: dict[Dimension, float],
    least_confident: Dimension, config: VerdictConfig,
) -> list[GoChange]:
    ranked: list[tuple[float, bool, int, GoChange]] = []
    for index, dimension in enumerate(Dimension):
        current = scores[dimension]
        for step in range(1, int((config.what_if.max_delta + EPSILON) / config.what_if.step) + 1):
            delta = step * config.what_if.step
            if current >= 5 or below(5, current + delta):
                break
            projected = scores | {dimension: min(5.0, current + delta)}
            total = weighted_score(projected, weights)
            if classify(projected, total, config.thresholds) != VerdictLabel.GO:
                continue
            stable = sensitivity(projected, weights, least_confident, VerdictLabel.GO, config).flipped == 0
            ranked.append((delta, not stable, index, GoChange(
                change=f"Raise {dimension.value} to {projected[dimension]:g}",
                dimension=dimension, delta=delta, new_score=round(total, 2),
                new_verdict=VerdictLabel.GO, stable_after=stable,
            )))
            break
    return [item[-1] for item in sorted(ranked)[:3]]


def evaluate(request: VerdictRequest, config: VerdictConfig) -> Verdict:
    weights = request.weights if request.weights is not None else config.weights[cast(Goal, request.goal)]
    by_weight = {dimension: getattr(weights, dimension.value) for dimension in Dimension}
    scores = adjusted_scores(request, config)
    numeric = {score.dimension: score.score for score in scores if score.score is not None}
    inputs = request.gate_inputs
    verdict = Verdict(
        idea_id=request.idea_id, version=request.version, run_id=request.run_id,
        verdict=VerdictLabel.INSUFFICIENT_EVIDENCE, gates=Gates(), weights=weights,
        thresholds=config.thresholds, scores=scores,
        versions=VerdictVersions(
            engine_version=config.versions.engine, rubric_set_version=request.rubric_set_version,
            profile_version=request.profile_version, config_hash=config.config_hash,
        ),
    )
    for name, passed, details in gate_checks(inputs, numeric.get(Dimension.DIFFERENTIATION), config):
        verdict.gate_details[name] = details
        setattr(verdict.gates, name, "pass" if passed else "fail")
        if passed:
            continue
        verdict.failed_gate = name
        if name == "evidence":
            details["message"] = (
                f"Need at least {config.gates.min_sources} sources on "
                f"{config.gates.min_platforms} platforms."
            )
        else:
            verdict.verdict = VerdictLabel.NO_GO
        if name == "feasibility":
            gap = inputs.estimated_hours - inputs.available_hours
            verdict.hours_gap = gap
            details["message"] = f"Estimated effort exceeds available hours by {gap:g}."
            verdict.what_would_make_go = [GoChange(change=f"Reduce estimated hours by {gap:g}", delta=gap)]
        elif name == "risk":
            verdict.blockers = list(inputs.blockers)
            details["message"] = "Blockers: " + ", ".join(inputs.blockers)
        elif name == "duplicate":
            verdict.duplicate_product = inputs.duplicate.product
            product = inputs.duplicate.product or "Existing product"
            details["message"] = f"{product} meets the duplicate gate criteria."
            threshold = config.gates.differentiation_for_duplicate
            verdict.what_would_make_go = [GoChange(
                change=f"Raise differentiation to at least {threshold:g}", dimension=Dimension.DIFFERENTIATION,
                delta=threshold - numeric[Dimension.DIFFERENTIATION],
            )]
        return verdict

    verdict.missing = [score.dimension for score in scores if score.abstained]
    if verdict.missing:
        return verdict
    verdict.confidence = overall_confidence(scores, inputs.n_sources, config)
    if below(verdict.confidence, config.confidence.abstain_below):
        return verdict

    total = weighted_score(numeric, by_weight)
    verdict.score = round(total, 2)
    verdict.verdict = classify(numeric, total, config.thresholds)
    minimum = min(numeric.values())
    weakest = [dimension for dimension in Dimension
               if isclose(numeric[dimension], minimum, abs_tol=EPSILON, rel_tol=0)]
    verdict.weakest_dimension = max(weakest, key=by_weight.__getitem__)
    least_confident = min(scores, key=lambda score: score.confidence).dimension
    verdict.sensitivity = sensitivity(numeric, by_weight, least_confident, verdict.verdict, config)
    verdict.stability = Stability.BORDERLINE if verdict.sensitivity.flipped else Stability.STABLE
    verdict.what_would_make_go = score_candidates(numeric, by_weight, least_confident, config)
    return verdict
