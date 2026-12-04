"""Load the pinned, offline CPU encoder only when changed text needs embeddings."""

import json
import os
from collections.abc import Callable
from typing import Any

Embed = Callable[[list[str]], list[list[float]]]


class LocalEncoder:
    def __init__(self) -> None:
        self.model: Any = None

    def __call__(self, texts: list[str]) -> list[list[float]]:
        if self.model is None:
            import torch  # type: ignore[import-not-found]
            from sentence_transformers import SentenceTransformer  # type: ignore[import-not-found]

            torch.set_num_threads(1)
            self.model = SentenceTransformer(
                os.environ.get("KB_MODEL_DIR", "/opt/models/bge-small-en-v1.5"),
                device="cpu",
                local_files_only=True,
                trust_remote_code=False,
            )
        vectors: list[list[float]] = self.model.encode(
            texts,
            batch_size=16,
            normalize_embeddings=True,
            show_progress_bar=False,
        ).tolist()
        return vectors


def vector_literal(vector: list[float]) -> str:
    if len(vector) != 384:
        raise ValueError("Expected a 384-dimensional embedding")
    return json.dumps(vector, separators=(",", ":"), allow_nan=False)
