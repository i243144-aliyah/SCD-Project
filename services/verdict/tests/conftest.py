from collections.abc import Callable
from typing import Any

import pytest
from ideacommon.schemas import Dimension, VerdictRequest


@pytest.fixture
def make_request() -> Callable[..., VerdictRequest]:
    def make(
        scores: tuple[float, ...] = (3.5, 2, 3, 4, 3.5, 4.5),
        confidence: float = 0.8,
        **overrides: Any,
    ) -> VerdictRequest:
        return VerdictRequest.model_validate({
            "goal": "portfolio",
            "run_id": "run_example",
            "idea_id": "idea_example",
            "version": 2,
            "profile_version": 3,
            "rubric_set_version": "r5",
            "scores": [
                {"dimension": dimension, "score": score, "confidence": confidence,
                 "evidence_ids": [f"card_{index:08x}#c0"]}
                for index, (dimension, score) in enumerate(zip(Dimension, scores, strict=True))
            ],
            "gate_inputs": {
                "n_sources": 3, "n_platforms": 2, "estimated_hours": 40, "available_hours": 40,
                "blockers": [], "duplicate": {"flag": False},
            },
        } | overrides)
    return make
