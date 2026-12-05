"""Tests for analyst trends service."""

from datetime import date

import pytest

from src.services.trends import compute_slopes


def _make_stats(niche_id: str, launches_by_month: list[int]) -> list[dict]:
    base = date(2024, 1, 1)
    rows = []
    for i, v in enumerate(launches_by_month):
        month = date(2024, 1 + i // 12 if i < 12 else 2025, (i % 12) + 1, )
        # Simpler: just use sequential months
        rows.append({"niche_id": niche_id, "month": date(2024 + i // 12, (i % 12) + 1, 1), "launches": v})
    return rows


def test_rising_trend():
    stats = _make_stats("n1", [1, 2, 3, 4, 5, 6])
    result = compute_slopes(stats, min_months=3)
    assert result["n1"]["label"] == "rising"
    assert result["n1"]["slope"] > 0


def test_saturated_trend():
    stats = _make_stats("n2", [10, 8, 6, 4, 2, 0])
    result = compute_slopes(stats, min_months=3)
    assert result["n2"]["label"] == "saturated"
    assert result["n2"]["slope"] < 0


def test_flat_trend():
    stats = _make_stats("n3", [5, 5, 5, 5, 5, 5])
    result = compute_slopes(stats, min_months=3)
    assert result["n3"]["label"] == "flat"
    assert abs(result["n3"]["slope"]) < 0.1


def test_insufficient_data_returns_flat():
    stats = _make_stats("n4", [1, 2])
    result = compute_slopes(stats, min_months=3)
    assert result["n4"]["label"] == "flat"
    assert result["n4"]["slope"] == 0.0


def test_multiple_niches_independent():
    stats = (
        _make_stats("rising", [1, 2, 3, 4, 5, 6])
        + _make_stats("flat", [5, 5, 5, 5, 5, 5])
        + _make_stats("saturated", [6, 5, 4, 3, 2, 1])
    )
    result = compute_slopes(stats, min_months=3)
    assert result["rising"]["label"] == "rising"
    assert result["flat"]["label"] == "flat"
    assert result["saturated"]["label"] == "saturated"
