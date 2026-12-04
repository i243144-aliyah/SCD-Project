from collections.abc import Callable
from math import fsum
from random import Random

import pytest
from ideacommon.schemas import (
    AcceptedObjection,
    Dimension,
    Stability,
    VerdictRequest,
    Weights,
)

from services.verdict.src.config import load_config
from services.verdict.src.engine import (
    adjusted_scores,
    evaluate,
    overall_confidence,
    sensitivity_inputs,
    weighted_score,
)

CONFIG = load_config()


def test_worked_example_and_projection(make_request: Callable[..., VerdictRequest]) -> None:
    request = make_request()
    result = evaluate(request, CONFIG)
    assert (result.score, result.verdict, result.stability) == (70.5, "GO", Stability.BORDERLINE)
    assert result.sensitivity is not None
    assert any(
        (flip.dimension, flip.adjustment, flip.verdict) == ("feasibility", -0.2, "PIVOT")
        for flip in result.sensitivity.flips
    )
    competition = next(item for item in result.what_would_make_go if item.dimension == Dimension.COMPETITION)
    assert (competition.delta, competition.new_score) == (0.5, 72.0)
    weights = {dimension: result.weights.model_dump()[dimension] for dimension in Dimension}
    scores = dict(zip(Dimension, (3.5, 2.0, 3.0, 4.0, 3.5, 4.5), strict=True))
    scenarios = list(sensitivity_inputs(scores, weights, Dimension.DEMAND_PAIN, 20))
    assert weighted_score(scenarios[7][2], scenarios[7][3]) == pytest.approx(69.8666666667)
    projected = evaluate(make_request(scores=(3.5, 3, 3, 4, 3.5, 4.5)), CONFIG)
    assert (projected.score, projected.verdict, projected.stability) == (73.5, "GO", "STABLE")
    assert projected.sensitivity is not None and projected.sensitivity.runs == 14
    assert weighted_score(scores | {Dimension.COMPETITION: 3}, scenarios[7][3]) == pytest.approx(
        73.0666666667,
    )


@pytest.mark.parametrize(("total", "label"), [(70, "GO"), (69.99, "PIVOT"), (50, "PIVOT"), (49.99, "NO-GO")])
def test_threshold_edges(make_request: Callable[..., VerdictRequest], total: float, label: str) -> None:
    result = evaluate(make_request(scores=(total / 20,) * 6), CONFIG)
    assert (result.score, result.verdict) == (total, label)


@pytest.mark.parametrize(("scores", "label"), [
    ((1.5, 5, 5, 5, 5, 5), "GO"),
    ((1.49, 5, 5, 5, 5, 5), "PIVOT"),
    ((1.49, 1, 1, 1, 1, 1), "NO-GO"),
    ((5, 5, 5, 5, 5, 0), "GO"),
])
def test_floor(
    make_request: Callable[..., VerdictRequest], scores: tuple[float, ...], label: str,
) -> None:
    assert evaluate(make_request(scores=scores), CONFIG).verdict == label


@pytest.mark.parametrize(("overrides", "gate", "label"), [
    ({"n_sources": 2}, "evidence", "INSUFFICIENT_EVIDENCE"),
    ({"n_platforms": 1}, "evidence", "INSUFFICIENT_EVIDENCE"),
    ({"estimated_hours": 41}, "feasibility", "NO-GO"),
    ({"blockers": ["privacy blocker"]}, "risk", "NO-GO"),
    ({"duplicate": {"flag": True, "product": "Existing"}}, "duplicate", "NO-GO"),
    ({"n_sources": 2, "estimated_hours": 41}, "evidence", "INSUFFICIENT_EVIDENCE"),
])
def test_gate_failures(
    make_request: Callable[..., VerdictRequest], overrides: dict[str, object], gate: str, label: str,
) -> None:
    data = make_request(scores=(4, 4, 2.9, 4, 4, 4)).model_dump()
    data["gate_inputs"].update(overrides)
    result = evaluate(VerdictRequest.model_validate(data), CONFIG)
    assert (result.failed_gate, result.verdict, result.score) == (gate, label, None)
    assert result.gates.model_dump()[gate] == "fail"
    assert list(result.gate_details)[-1] == gate
    details = result.gate_details[gate]
    assert isinstance(details, dict)
    assert details["message"] == {
        "evidence": "Need at least 3 sources on 2 platforms.",
        "feasibility": "Estimated effort exceeds available hours by 1.",
        "risk": "Blockers: privacy blocker",
        "duplicate": "Existing meets the duplicate gate criteria.",
    }[gate]
    if gate == "feasibility":
        assert result.hours_gap == 1
        assert result.what_would_make_go[0].delta == 1
    if gate == "risk":
        assert result.blockers == ["privacy blocker"]
    if gate == "duplicate":
        assert result.duplicate_product == "Existing"
        assert result.what_would_make_go[0].delta == pytest.approx(0.1)


def test_gate_boundaries(make_request: Callable[..., VerdictRequest]) -> None:
    data = make_request().model_dump()
    data["gate_inputs"]["duplicate"] = {"flag": True, "product": "Existing"}
    result = evaluate(VerdictRequest.model_validate(data), CONFIG)
    assert set(result.gates.model_dump().values()) == {"pass"}


def test_abstention_and_confidence(make_request: Callable[..., VerdictRequest]) -> None:
    request = make_request()
    data = request.model_dump()
    data["scores"][1].update(abstained=True, score=None)
    abstained = evaluate(VerdictRequest.model_validate(data), CONFIG)
    assert abstained.verdict == "INSUFFICIENT_EVIDENCE"
    assert abstained.missing == [Dimension.COMPETITION]
    assert abstained.score is None
    data["gate_inputs"]["n_sources"] = 2
    assert not evaluate(VerdictRequest.model_validate(data), CONFIG).missing

    for confidence, label in [(0.5, "GO"), (0.499, "INSUFFICIENT_EVIDENCE")]:
        result = evaluate(make_request(confidence=(confidence - 0.18) / 0.7), CONFIG)
        assert result.confidence == pytest.approx(confidence)
        assert result.verdict == label
    assert overall_confidence(list(request.scores), 2, CONFIG) == pytest.approx(0.68)
    assert overall_confidence(list(request.scores), 5, CONFIG) == pytest.approx(0.86)
    assert overall_confidence(list(request.scores), 8, CONFIG) == pytest.approx(0.86)


def test_challenge_cap_and_gate_order(make_request: Callable[..., VerdictRequest]) -> None:
    request = make_request(confidence=0.25)
    for count, expected_score, expected_confidence in [(2, 2.0, 0.05), (3, 2.0, 0.0)]:
        objections = [
            AcceptedObjection(dimension=Dimension.DIFFERENTIATION, objection_id=str(index))
            for index in range(count)
        ]
        challenged = request.model_copy(update={"accepted_objections": objections})
        adjusted = adjusted_scores(challenged, CONFIG)[2]
        assert adjusted.score == expected_score
        assert adjusted.confidence == pytest.approx(expected_confidence)
        duplicate = request.gate_inputs.duplicate.model_copy(update={"flag": True, "product": "Existing"})
        with_duplicate = challenged.model_copy(update={
            "gate_inputs": request.gate_inputs.model_copy(update={"duplicate": duplicate}),
        })
        assert evaluate(with_duplicate, CONFIG).failed_gate == "duplicate"


def test_sensitivity_conserves_weight_and_clamps() -> None:
    scores = dict.fromkeys(Dimension, 0.0)
    for weights in (dict.fromkeys(Dimension, 100 / 6), scores | {Dimension.DEMAND_PAIN: 100.0}):
        runs = list(sensitivity_inputs(scores, weights, Dimension.DEMAND_PAIN, 20))
        assert len(runs) == 14
        assert [(dim, adjustment) for dim, adjustment, _, _ in runs[:12]] == [
            (dim, adjustment) for dim in Dimension for adjustment in (0.2, -0.2)
        ]
        for _, _, varied_scores, varied_weights in runs:
            assert fsum(varied_weights.values()) == pytest.approx(100, abs=1e-9)
            assert all(0 <= value <= 5 for value in varied_scores.values())
        assert runs[-1][2][Dimension.DEMAND_PAIN] == 0
    raised = dict.fromkeys(Dimension, 5.0)
    assert list(sensitivity_inputs(raised, weights, Dimension.DEMAND_PAIN, 20))[-2][2] == raised


def test_determinism_and_monotonicity(make_request: Callable[..., VerdictRequest]) -> None:
    request = make_request()
    payload = evaluate(request, CONFIG).model_dump_json()
    assert all(evaluate(request, CONFIG).model_dump_json() == payload for _ in range(100))
    rng = Random(42)
    for _ in range(100):
        raw_weights = {dimension: rng.random() for dimension in Dimension}
        weights = {dimension: weight * 100 / fsum(raw_weights.values())
                   for dimension, weight in raw_weights.items()}
        scores = {dimension: rng.uniform(0, 5) for dimension in Dimension}
        for dimension in Dimension:
            improved = scores | {dimension: rng.uniform(scores[dimension], 5)}
            assert weighted_score(improved, weights) >= weighted_score(scores, weights)


def test_what_if_ranking_and_weakest(make_request: Callable[..., VerdictRequest]) -> None:
    weights = Weights(demand_pain=20, competition=20, differentiation=20, feasibility=20, risk=20, learning=0)
    request = make_request(scores=(3.4, 3.4, 3.4, 3.4, 3.4, 3.4), goal=None, weights=weights)
    result = evaluate(request, CONFIG)
    # The first canonical dimension is also the least confident and loses its bump in one trial.
    assert [(item.dimension, item.delta, item.stable_after) for item in result.what_would_make_go] == [
        (Dimension.DEMAND_PAIN, 0.5, False), (Dimension.COMPETITION, 0.5, False),
        (Dimension.DIFFERENTIATION, 0.5, False),
    ]
    assert result.weakest_dimension == Dimension.DEMAND_PAIN
    zero = evaluate(make_request(scores=(0,) * 6), CONFIG)
    assert zero.weakest_dimension == Dimension.FEASIBILITY
    assert not zero.what_would_make_go
    assert not evaluate(make_request(scores=(5,) * 6), CONFIG).what_would_make_go


def test_what_if_prefers_stability_at_equal_delta(
    make_request: Callable[..., VerdictRequest],
) -> None:
    data = make_request(scores=(3.4, 2.4, 4.2, 4.1, 3.1, 4.2)).model_dump()
    data["scores"][1]["confidence"] = 0.75
    result = evaluate(VerdictRequest.model_validate(data), CONFIG)
    assert [(item.dimension, item.delta, item.stable_after) for item in result.what_would_make_go] == [
        (Dimension.COMPETITION, 0.5, True), (Dimension.DEMAND_PAIN, 0.5, False),
        (Dimension.DIFFERENTIATION, 0.5, False),
    ]
