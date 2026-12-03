import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from ideacommon.schemas import DimensionScore, EvidenceItem, Profile, RunEvent, Thresholds, Weights
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[3]


def test_export_matches_repository(tmp_path: Path) -> None:
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/export_schemas.py"), "--output-dir", str(tmp_path)],
        check=True,
        timeout=15,
    )
    expected = {path.name: path.read_bytes() for path in (ROOT / "schemas").glob("*.json")}
    actual = {path.name: path.read_bytes() for path in tmp_path.glob("*.json")}
    assert "Verdict.json" in actual and "TraceRecord.json" in actual
    assert actual == expected


@pytest.mark.parametrize("evidence_id", ["card_8f21#c2", "card_01234567#abc", "card_ffffffff#c2"])
def test_rejects_invalid_or_mismatched_evidence(evidence_id: str) -> None:
    with pytest.raises(ValidationError, match="evidence_id"):
        EvidenceItem.model_validate({
            "evidence_id": evidence_id, "card_id": "card_01234567", "quote": "Export is slow",
            "source": "hackernews", "url": "https://example.test", "retrieved_at": "2026-12-03T00:00Z",
        })


@pytest.mark.parametrize(
    ("field", "value"), [("score", -0.1), ("score", 5.1), ("confidence", 1.01),
                         ("confidence", -0.01), ("dimension", "novelty")],
)
def test_score_bounds(field: str, value: object) -> None:
    data: dict[str, Any] = {
        "dimension": "demand_pain", "score": 0, "confidence": 1,
        "evidence_ids": ["card_01234567#c2"], "features": {}, "reason": "Example",
        "rubric_version": "r1", "model": "test",
    }
    assert DimensionScore.model_validate(data).extras == {}
    data[field] = value
    with pytest.raises(ValidationError, match=field):
        DimensionScore.model_validate(data)


def test_profile_weights_thresholds_and_events() -> None:
    profile = Profile.model_validate({
        "user_id": "u_12", "skills": ["python"], "hours_per_week": 10,
        "weeks_available": 12, "team_size": 2, "compute": "laptop",
        "goal": "course_project", "interests": [],
    })
    assert profile.profile_version == 1
    weights = Weights(
        demand_pain=25, competition=20, differentiation=20, feasibility=15, risk=15, learning=5,
    )
    assert weights.learning == 5
    with pytest.raises(ValidationError, match="sum to 100"):
        Weights.model_validate(weights.model_dump() | {"learning": 4})
    with pytest.raises(ValidationError, match="must not exceed"):
        Thresholds(T_no=75)
    with pytest.raises(ValidationError, match="type"):
        RunEvent.model_validate({"run_id": "r", "type": "unknown"})
