"""Tests for resolve_labels (P26)."""

from __future__ import annotations


def test_compute_kappa_perfect_agreement():
    from jobs.evaluation.resolve_labels import compute_kappa
    a = {"i1": "GO", "i2": "NO-GO", "i3": "PIVOT"}
    b = {"i1": "GO", "i2": "NO-GO", "i3": "PIVOT"}
    stats = compute_kappa(a, b)
    assert stats["agreement"] == 1.0
    assert stats["kappa"] == 1.0
    assert stats["n"] == 3


def test_compute_kappa_no_agreement():
    from jobs.evaluation.resolve_labels import compute_kappa
    a = {"i1": "GO", "i2": "GO"}
    b = {"i1": "NO-GO", "i2": "NO-GO"}
    stats = compute_kappa(a, b)
    assert stats["agreement"] == 0.0
    assert stats["kappa"] <= 0


def test_compute_kappa_empty():
    from jobs.evaluation.resolve_labels import compute_kappa
    stats = compute_kappa({}, {})
    assert stats["n"] == 0


def test_find_disagreements():
    from jobs.evaluation.resolve_labels import find_disagreements
    a = {"i1": "GO", "i2": "GO", "i3": "PIVOT"}
    b = {"i1": "GO", "i2": "NO-GO", "i3": "PIVOT"}
    disag = find_disagreements(a, b, "alice", "bob")
    assert len(disag) == 1
    assert disag[0]["id"] == "i2"
    assert disag[0]["alice"] == "GO"
    assert disag[0]["bob"] == "NO-GO"


def test_merge_and_write_agreements_only():
    from jobs.evaluation.resolve_labels import merge_and_write
    a = {"i1": "GO", "i2": "PIVOT"}
    b = {"i1": "GO", "i2": "PIVOT"}
    final = merge_and_write(a, b, "alice", "bob", {})
    assert len(final) == 2
    assert all(f["resolved_by"] == "agreement" for f in final)


def test_merge_with_resolutions():
    from jobs.evaluation.resolve_labels import merge_and_write
    a = {"i1": "GO", "i2": "PIVOT"}
    b = {"i1": "NO-GO", "i2": "PIVOT"}
    resolutions = {"i1": {"label": "PIVOT", "resolved_by": "consensus"}}
    final = merge_and_write(a, b, "alice", "bob", resolutions)
    assert len(final) == 2
    resolved_item = next(f for f in final if f["id"] == "i1")
    assert resolved_item["label"] == "PIVOT"
    assert resolved_item["resolved_by"] == "consensus"


def test_check_requirements_pass():
    from jobs.evaluation.resolve_labels import check_requirements
    items = []
    for v in ["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]:
        for i in range(8):
            items.append({"id": f"{v}_{i}", "label": v})
    assert check_requirements(items) is True


def test_check_requirements_fail_count():
    from jobs.evaluation.resolve_labels import check_requirements
    items = [{"id": f"i{i}", "label": "GO"} for i in range(5)]
    assert check_requirements(items) is False
