"""Read recorded Scout captures, including complete lines from interrupted runs."""

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from ideacommon.scouts import RawItem, ScoutManifest
from pydantic import ValidationError


def captures(root: Path) -> Iterator[tuple[str, datetime, RawItem | None]]:
    timestamps: dict[tuple[str, str], datetime] = {}
    manifests = root / "manifests.jsonl"
    if manifests.is_file():
        with manifests.open("rb") as records:
            for line in records:
                if not line.endswith(b"\n"):
                    break
                try:
                    manifest = ScoutManifest.model_validate_json(line)
                except ValidationError:
                    continue
                finished = manifest.finished_at.astimezone(UTC)
                timestamps.setdefault((manifest.source, finished.date().isoformat()), finished)
    for path in sorted(root.glob("*/*.jsonl")):
        source = path.parent.name
        fallback = datetime.fromtimestamp(path.stat().st_mtime, UTC)
        fetched_at = timestamps.get((source, path.stem), fallback)
        with path.open("rb") as records:
            for line in records:
                if not line.endswith(b"\n"):
                    break
                try:
                    item = RawItem.model_validate(json.loads(line))
                except (ValueError, UnicodeError):
                    yield source, fetched_at, None
                    continue
                yield source, fetched_at, item if item.source == source else None
