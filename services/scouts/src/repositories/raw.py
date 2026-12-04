"""PVC-backed JSONL, manifests and circuit state shared by API and CronJobs."""

import fcntl
import json
import os
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import BinaryIO

from ideacommon.scouts import RawItem, ScoutManifest
from ideacommon.sources import Source
from pydantic import ValidationError


class RawStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.manifests = root / "manifests.jsonl"

    @contextmanager
    def lock(self, directory: Path, name: str) -> Iterator[None]:
        directory.mkdir(parents=True, exist_ok=True)
        with (directory / name).open("a", encoding="utf-8") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield

    @staticmethod
    def repair_tail(file: BinaryIO) -> None:
        file.seek(0, os.SEEK_END)
        end = file.tell()
        if not end:
            return
        file.seek(end - 1)
        if file.read(1) != b"\n":
            file.seek(max(0, end - 65536))
            offset = file.tell()
            last = file.read().rfind(b"\n")
            if last == -1 and offset:
                raise OSError("Raw JSONL contains an overlong incomplete record")
            file.truncate(offset + last + 1 if last >= 0 else 0)

    def append_rows(self, path: Path, rows: Iterator[str]) -> None:
        with path.open("a+b") as file:
            self.repair_tail(file)
            for row in rows:
                file.write((row + "\n").encode())
            file.flush()
            os.fsync(file.fileno())

    def snapshot(self, source: Source) -> tuple[set[str], set[str]]:
        directory = self.root / source
        with self.lock(directory, ".lock"):
            return self.identities(directory)

    @staticmethod
    def identities(directory: Path) -> tuple[set[str], set[str]]:
        ids, urls = set[str](), set[str]()
        for path in directory.glob("????-??-??.jsonl"):
            with path.open("rb") as stream:
                for line in stream:
                    if not line.endswith(b"\n"):
                        continue
                    try:
                        item = RawItem.model_validate_json(line)
                    except ValidationError:
                        raise OSError(f"Malformed raw record in {path.name}") from None
                    ids.add(item.external_id)
                    urls.add(str(item.url))
        return ids, urls

    def append(self, source: Source, day: date, candidates: list[RawItem]) -> tuple[int, int]:
        directory = self.root / source
        with self.lock(directory, ".lock"):
            ids, urls = self.identities(directory)
            fresh = []
            for item in candidates:
                if item.external_id in ids or str(item.url) in urls:
                    continue
                ids.add(item.external_id)
                urls.add(str(item.url))
                fresh.append(item)
            if fresh:
                self.append_rows(directory / f"{day.isoformat()}.jsonl", (item.model_dump_json() for item in fresh))
            return len(fresh), len(candidates) - len(fresh)

    def manifest(self, record: ScoutManifest) -> None:
        with self.lock(self.root, ".manifest.lock"):
            self.append_rows(self.manifests, iter((record.model_dump_json(),)))

    def manifest_errors(self) -> Counter[Source]:
        errors: Counter[Source] = Counter()
        try:
            with self.manifests.open("rb") as file:
                for line in file:
                    if line.endswith(b"\n"):
                        manifest = ScoutManifest.model_validate_json(line)
                        errors[manifest.source] += manifest.errors
        except FileNotFoundError:
            pass
        return errors

    def circuit_open(self, source: Source, now: float) -> bool:
        directory = self.root / source
        with self.lock(directory, ".lock"):
            return self.circuit_state(directory)[1] > now

    @staticmethod
    def circuit_state(directory: Path) -> tuple[int, float]:
        path = directory / ".circuit.json"
        if not path.is_file():
            return 0, 0.0
        data = json.loads(path.read_text(encoding="utf-8"))
        return int(data["failures"]), float(data["open_until"])

    def record_attempt(
        self, source: Source, successful: bool, threshold: int, now: float, cooldown: int,
    ) -> bool:
        directory = self.root / source
        with self.lock(directory, ".lock"):
            previous, opened = self.circuit_state(directory)
            if opened > now:
                return True
            # A probe after cooldown starts a fresh failure window.
            failures = 0 if successful else (0 if opened else previous) + 1
            opened = now + cooldown if failures >= threshold else 0.0
            temporary = directory / ".circuit.tmp"
            temporary.write_text(json.dumps({"failures": failures, "open_until": opened}), encoding="utf-8")
            temporary.replace(directory / ".circuit.json")
            return bool(opened)
