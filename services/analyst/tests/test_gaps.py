"""Tests for analyst gaps service."""

import numpy as np
import pytest

from src.services.gaps import detect_gaps


def _make_embedding(values: list[float]) -> str:
    return "[" + ",".join(str(v) for v in values) + "]"


def _make_card(card_id: str, niche: str, vec: list[float]) -> dict:
    return {"card_id": card_id, "niche": niche, "embedding_text": _make_embedding(vec)}


def test_similar_niches_not_a_gap():
    # Same direction = high similarity, should NOT be a gap
    rows = [
        _make_card("c1", "n1", [1.0, 0.0, 0.0, 0.0]),
        _make_card("c2", "n1", [0.9, 0.1, 0.0, 0.0]),
        _make_card("c3", "n2", [0.95, 0.05, 0.0, 0.0]),
        _make_card("c4", "n2", [0.85, 0.15, 0.0, 0.0]),
    ]
    gaps = detect_gaps(rows, gap_threshold=0.55, min_cards=2)
    assert gaps == []


def test_orthogonal_niches_are_gaps():
    rows = [
        _make_card("c1", "n1", [1.0, 0.0, 0.0, 0.0]),
        _make_card("c2", "n1", [1.0, 0.0, 0.0, 0.0]),
        _make_card("c3", "n2", [0.0, 1.0, 0.0, 0.0]),
        _make_card("c4", "n2", [0.0, 1.0, 0.0, 0.0]),
    ]
    gaps = detect_gaps(rows, gap_threshold=0.55, min_cards=2)
    assert len(gaps) == 1
    assert gaps[0]["niche_a"] in ("n1", "n2")
    assert gaps[0]["similarity"] < 0.1


def test_min_cards_filter():
    # n2 has only 1 card — should be filtered out
    rows = [
        _make_card("c1", "n1", [1.0, 0.0, 0.0, 0.0]),
        _make_card("c2", "n1", [1.0, 0.0, 0.0, 0.0]),
        _make_card("c3", "n2", [0.0, 1.0, 0.0, 0.0]),
    ]
    gaps = detect_gaps(rows, gap_threshold=0.55, min_cards=2)
    assert gaps == []


def test_gap_id_format():
    rows = [
        _make_card("c1", "aaa", [1.0, 0.0, 0.0, 0.0]),
        _make_card("c2", "aaa", [1.0, 0.0, 0.0, 0.0]),
        _make_card("c3", "zzz", [0.0, 1.0, 0.0, 0.0]),
        _make_card("c4", "zzz", [0.0, 1.0, 0.0, 0.0]),
    ]
    gaps = detect_gaps(rows, gap_threshold=0.55, min_cards=2)
    assert all(g["id"].startswith("gap_") for g in gaps)
