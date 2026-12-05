"""Trend analysis: compute slope and label for each niche."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any


def compute_trend_label(slope: float, cfg: dict[str, Any]) -> str:
    rising = cfg.get("rising_threshold", 0.5)
    saturated = cfg.get("saturated_threshold", -0.3)
    if slope >= rising:
        return "rising"
    if slope <= saturated:
        return "saturated"
    return "flat"


def compute_slopes(
    stats_rows: list[dict[str, Any]],
    min_months: int = 3,
    rising_threshold: float = 0.5,
    saturated_threshold: float = -0.3,
) -> dict[str, dict[str, Any]]:
    """Compute trend slope and label per niche.

    Returns mapping niche_id -> {slope, label}.
    Niches with fewer than min_months data points get slope=0, label='flat'.
    """
    by_niche: dict[str, list[tuple[date, int]]] = defaultdict(list)
    for row in stats_rows:
        by_niche[row["niche_id"]].append((row["month"], row["launches"]))

    result: dict[str, dict[str, Any]] = {}
    for niche_id, points in by_niche.items():
        points.sort(key=lambda x: x[0])
        if len(points) < min_months:
            result[niche_id] = {"slope": 0.0, "label": "flat"}
            continue

        # Ordinary least squares slope (x = month index)
        n = len(points)
        x_vals = list(range(n))
        y_vals = [p[1] for p in points]
        x_mean = sum(x_vals) / n
        y_mean = sum(y_vals) / n
        num = sum((x - x_mean) * (y - y_mean) for x, y in zip(x_vals, y_vals))
        den = sum((x - x_mean) ** 2 for x in x_vals)
        slope = num / den if den != 0 else 0.0

        label = "rising" if slope >= rising_threshold else (
            "saturated" if slope <= saturated_threshold else "flat"
        )
        result[niche_id] = {"slope": slope, "label": label}

    return result
