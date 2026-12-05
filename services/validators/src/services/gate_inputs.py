"""Compute gate inputs from features and scores."""

from __future__ import annotations

from typing import Any

from ..schemas import DimensionScoreOut, DuplicateOut, GateInputsResponse


def compute_gate_inputs(
    features: dict[str, Any],
    scores: list[DimensionScoreOut],
) -> GateInputsResponse:
    cited_sources: set[str] = set()

    for score in scores:
        for eid in score.evidence_ids:
            card_id = eid.split("#")[0] if "#" in eid else eid
            cited_sources.add(card_id)

    n_sources = len(cited_sources)
    n_platforms = int(features.get("n_platforms", 0))

    estimated_hours = float(features.get("base_hours", 0.0))
    for score in scores:
        multiplier = score.extras.get("complexity_multiplier")
        if multiplier is not None and score.dimension == "feasibility":
            estimated_hours *= float(multiplier)
            break

    available_hours = float(features.get("available_hours", 0.0))

    blockers: list[str] = []
    for score in scores:
        if score.dimension == "risk" and "blockers" in score.extras:
            for b in score.extras["blockers"]:
                if isinstance(b, dict):
                    blockers.append(str(b.get("name", str(b))))
                else:
                    blockers.append(str(b))

    duplicate = DuplicateOut()
    for score in scores:
        if score.dimension == "competition" and "duplicate" in score.extras:
            dup = score.extras["duplicate"]
            if isinstance(dup, dict):
                duplicate = DuplicateOut(
                    flag=bool(dup.get("flag", False)),
                    product=dup.get("product"),
                )

    return GateInputsResponse(
        n_sources=n_sources,
        n_platforms=n_platforms,
        estimated_hours=estimated_hours,
        available_hours=available_hours,
        blockers=blockers,
        duplicate=duplicate,
    )
