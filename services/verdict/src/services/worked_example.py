"""Portfolio example from project description section 5.4."""

from ideacommon.schemas import (
    Dimension,
    DimensionScore,
    Gates,
    GoChange,
    Sensitivity,
    SensitivityFlip,
    Stability,
    Thresholds,
    Verdict,
    VerdictLabel,
    VerdictRequest,
    VerdictVersions,
    Weights,
)


def worked_example(request: VerdictRequest) -> Verdict:
    # TODO(P08/P10/P21): Replace this fixture with the real verdict engine.
    return Verdict(
        idea_id="idea_demo", version=1, run_id=str(request.run_id),
        verdict=VerdictLabel.GO, stability=Stability.BORDERLINE, score=70.5, confidence=0.74,
        gates=Gates(evidence="pass", feasibility="pass", risk="pass", duplicate="pass"),
        weights=Weights(
            demand_pain=15, competition=15, differentiation=15, feasibility=25, risk=10,
            learning=20,
        ),
        thresholds=Thresholds(),
        scores=[
            DimensionScore(
                dimension=dimension, score=score, confidence=confidence, evidence_ids=[], features={},
                reason="Synthetic score from the portfolio worked example.",
                rubric_version="fixture", model="fixture",
            )
            for dimension, score, confidence in zip(
                Dimension, (3.5, 2, 3, 4, 3.5, 4.5), (0.75, 0.81, 0.81, 0.81, 0.81, 0.81),
                strict=True,
            )
        ],
        weakest_dimension=Dimension.COMPETITION,
        what_would_make_go=[
            GoChange(
                change="Raise competition from 2.0 to 3.0", dimension=Dimension.COMPETITION,
                delta=1, new_score=73.5, new_verdict=VerdictLabel.GO, stable_after=True,
            ),
        ],
        sensitivity=Sensitivity(
            runs=14, flipped=4,
            flips=[
                SensitivityFlip(
                    dimension=Dimension.COMPETITION, adjustment=0.2, verdict=VerdictLabel.PIVOT,
                    kind="weight",
                ),
                SensitivityFlip(
                    dimension=Dimension.FEASIBILITY, adjustment=-0.2, verdict=VerdictLabel.PIVOT,
                    kind="weight",
                ),
                SensitivityFlip(
                    dimension=Dimension.LEARNING, adjustment=-0.2, verdict=VerdictLabel.PIVOT,
                    kind="weight",
                ),
                SensitivityFlip(
                    dimension=Dimension.DEMAND_PAIN, adjustment=-1, verdict=VerdictLabel.PIVOT,
                    kind="score",
                ),
            ],
        ),
        versions=VerdictVersions(
            engine_version="fixture", rubric_set_version="fixture", profile_version=1,
            config_hash="fixture",
        ),
    )
