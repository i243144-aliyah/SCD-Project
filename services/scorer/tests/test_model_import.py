from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from services.scorer.src.model_import import verify_model


def test_verify_model_returns_source_and_digest(tmp_path: Path) -> None:
    model = tmp_path / "model.gguf"
    model.write_bytes(b"test gguf payload")
    digest = hashlib.sha256(model.read_bytes()).hexdigest()

    result = verify_model(model, digest, "scorer-lora-v1.gguf")

    assert result == {
        "model_path": str(model),
        "model_name": "scorer-lora-v1.gguf",
        "sha256": digest,
        "verified": True,
    }


def test_verify_model_rejects_digest_mismatch(tmp_path: Path) -> None:
    model = tmp_path / "model.gguf"
    model.write_bytes(b"test gguf payload")

    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_model(model, "0" * 64, "scorer-lora-v1.gguf")


def test_verify_model_rejects_invalid_source_name(tmp_path: Path) -> None:
    model = tmp_path / "model.gguf"
    model.write_bytes(b"test gguf payload")
    digest = hashlib.sha256(model.read_bytes()).hexdigest()

    with pytest.raises(ValueError, match="file name"):
        verify_model(model, digest, "../model.gguf")
