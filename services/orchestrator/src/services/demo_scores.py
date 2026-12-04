"""Synthetic scorer inputs for the P05 thin slice."""

from uuid import UUID

from ideacommon.schemas import Dimension, RunCreate, VerdictRequest


def demo_verdict_request(run_id: UUID, request: RunCreate) -> VerdictRequest:
    # TODO(P10/P21): Replace these synthetic inputs with evidence-backed scorer output.
    return VerdictRequest.model_validate({
        "run_id": str(run_id),
        "idea_id": str(request.idea_id) if request.idea_id else "idea_demo",
        "version": request.idea_version or 1,
        "profile_version": request.profile.profile_version,
        "rubric_set_version": "fixture",
        "goal": "portfolio",
        "scores": [
            {
                "dimension": dimension,
                "score": score,
                "confidence": 0.75 if dimension == Dimension.COMPETITION else 0.81,
                "evidence_ids": [f"card_{index:08x}#c0"],
                "reason": "Synthetic score from the portfolio worked example.",
                "rubric_version": "fixture",
                "model": "fixture",
            }
            for index, (dimension, score) in enumerate(
                zip(Dimension, (3.5, 2, 3, 4, 3.5, 4.5), strict=True), start=1,
            )
        ],
        "gate_inputs": {
            "n_sources": 3, "n_platforms": 2, "estimated_hours": 40,
            "available_hours": 100, "blockers": [], "duplicate": {"flag": False},
        },
    })
