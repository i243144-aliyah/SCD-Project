"""Verify an imported GGUF model against the caller-provided digest."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path


def verify_model(model_path: Path, expected: str, source_name: str) -> dict[str, object]:
    expected = expected.lower()
    if len(expected) != 64 or any(char not in "0123456789abcdef" for char in expected):
        raise ValueError("MODEL_SHA256 must be a 64-character hexadecimal digest")
    if not source_name or re.fullmatch(r"[A-Za-z0-9._-]+", source_name) is None:
        raise ValueError("MODEL_SOURCE_NAME must be a file name")
    if not model_path.is_file():
        raise FileNotFoundError(f"Model file does not exist: {model_path}")

    digest = hashlib.sha256()
    with model_path.open("rb") as model_file:
        for block in iter(lambda: model_file.read(1024 * 1024), b""):
            digest.update(block)
    actual = digest.hexdigest()
    if actual != expected:
        raise ValueError("Model SHA-256 mismatch")
    return {
        "model_path": str(model_path),
        "model_name": source_name,
        "sha256": actual,
        "verified": True,
    }


def main() -> int:
    model_path = Path(os.environ.get("SCORER_MODEL_PATH", "/models/scorer.gguf"))
    verified = verify_model(
        model_path,
        os.environ.get("MODEL_SHA256", ""),
        os.environ.get("MODEL_SOURCE_NAME", ""),
    )
    print(json.dumps(verified, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
