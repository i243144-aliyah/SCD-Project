from __future__ import annotations

import builtins
import sys
from math import sqrt
from types import ModuleType
from typing import Any, cast

import pytest
from fastapi.routing import APIRoute
from ideacommon.config import Settings
from pydantic import SecretStr

from services.analyst.src.routes import niches
from services.analyst.src.schemas import ClassifyRequest


@pytest.mark.asyncio
async def test_empty_classification_skips_embedding_dependencies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def list_niches(_database_url: str) -> list[dict[str, Any]]:
        return []

    original_import = builtins.__import__

    def guarded_import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name in {"numpy", "sentence_transformers"}:
            raise AssertionError(f"unexpected heavy import: {name}")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    monkeypatch.setattr(niches, "list_niches", list_niches)

    router = niches.make_router(Settings(database_url=SecretStr("postgresql://test")))
    endpoint = next(
        route.endpoint for route in router.routes
        if isinstance(route, APIRoute) and route.path == "/niches/classify"
    )
    response = await endpoint(ClassifyRequest(text="An app for developers"))

    assert response.niche_id is None
    assert response.trend_growth == 0.0


@pytest.mark.asyncio
async def test_classification_returns_niche_trend(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def list_niches(_database_url: str) -> list[dict[str, Any]]:
        return [{"id": "n1", "name": "Developer Tools", "trend_slope": 0.31}]

    class FakeSentenceTransformer:
        def __init__(self, _model_name: str) -> None:
            pass

        def encode(self, texts: list[str]) -> list[list[float]]:
            return [[1.0, 0.0] for _ in texts]

    def dot(left: list[float], right: list[float]) -> float:
        return sum(a * b for a, b in zip(left, right, strict=True))

    def norm(vector: list[float]) -> float:
        return sqrt(sum(value * value for value in vector))

    numpy = cast(Any, ModuleType("numpy"))
    numpy.dot = dot
    numpy.linalg = ModuleType("numpy.linalg")
    numpy.linalg.norm = norm
    numpy.argmax = lambda values: max(range(len(values)), key=values.__getitem__)

    sentence_transformers = cast(Any, ModuleType("sentence_transformers"))
    sentence_transformers.SentenceTransformer = FakeSentenceTransformer
    monkeypatch.setitem(sys.modules, "numpy", numpy)
    monkeypatch.setitem(sys.modules, "numpy.linalg", numpy.linalg)
    monkeypatch.setitem(sys.modules, "sentence_transformers", sentence_transformers)
    monkeypatch.setattr(niches, "list_niches", list_niches)

    router = niches.make_router(Settings(database_url=SecretStr("postgresql://test")))
    endpoint = next(
        route.endpoint for route in router.routes
        if isinstance(route, APIRoute) and route.path == "/niches/classify"
    )
    response = await endpoint(ClassifyRequest(text="An app for developers"))

    assert response.niche_name == "Developer Tools"
    assert response.trend_growth == 0.31
