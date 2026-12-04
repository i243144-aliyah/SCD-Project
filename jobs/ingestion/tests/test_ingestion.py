"""Exercise deterministic ingestion without downloading the encoder."""

import json
import re
from pathlib import Path

import pytest

from jobs.ingestion.ingestion.normalise import (
    canonical_url,
    card_id,
    chunk_words,
    classify,
    extract_fields,
)
from jobs.ingestion.ingestion.pipeline import near_duplicate, title_key
from jobs.ingestion.ingestion.raw import captures


def test_canonical_id_keeps_identity_parameters() -> None:
    canonical = canonical_url("https://NEWS.YCOMBINATOR.COM:443/item?id=42&UTM_source=test#comment")
    assert canonical == "https://news.ycombinator.com/item?id=42"
    assert re.fullmatch(r"card_[0-9a-f]{8}", card_id(canonical))
    assert card_id(canonical) == card_id(canonical_url(canonical))
    assert card_id(canonical) != card_id(canonical.replace("42", "43"))


def test_fields_and_chunks() -> None:
    assert extract_fields("Forecast data. Built for teachers. I wish it exported CSV.", "Tool") == (
        "Forecast data.",
        "I wish it exported CSV.",
        "teachers",
    )
    assert extract_fields("Forecast data.", "Tool") == ("Forecast data.", None, None)
    chunks = list(chunk_words(" ".join(str(word) for word in range(221))))
    assert [len(part.split()) for part in chunks] == [120, 120, 21]
    assert chunks[0].split()[-20:] == chunks[1].split()[:20]


@pytest.mark.parametrize(
    "phrase",
    [
        "I wish",
        "annoying",
        "frustrating",
        "looking for",
        "alternative to",
        "doesn’t support",
    ],
)
def test_complaint_lexicon(phrase: str) -> None:
    assert classify(f"Tool: {phrase} offline mode", "launch") == "complaint"
    assert classify("A portable planner for tablets", "launch") == "launch"


def test_near_duplicate_requires_title_and_cosine() -> None:
    title = "Portable offline planner"
    candidates = [(title_key("Portable offline planner!"), [1.0, 0.0])]
    assert near_duplicate(title, [1.0, 0.0], candidates)
    assert not near_duplicate(title, [0.0, 1.0], candidates)
    assert not near_duplicate("Meal delivery app", [1.0, 0.0], candidates)


def test_raw_ignores_unfinished_write_and_reports_invalid_line(tmp_path: Path) -> None:
    folder = tmp_path / "hn"
    folder.mkdir()
    record = {
        "source": "hn",
        "external_id": "42",
        "url": "https://example.com/x",
        "title": "Test",
        "text": "Sample",
        "kind": "launch",
    }
    (folder / "2026-12-01.jsonl").write_text(json.dumps(record) + '\n{}\n{"')
    rows = list(captures(tmp_path))
    assert len(rows) == 2
    assert rows[0][2] is not None
    assert rows[1][2] is None
