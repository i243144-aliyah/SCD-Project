from __future__ import annotations

import asyncio
from pathlib import Path
from threading import Event, Lock
from typing import Any

import pytest
from ideacommon.config import Settings

from services.scorer.src.services.finetuned import FineTunedScorer


class FakeModel:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}

    def create_chat_completion(self, **kwargs: Any) -> dict[str, Any]:
        self.kwargs = kwargs
        return {
            "choices": [{"message": {"content": '{"score": 3.5}'}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 4},
        }


def test_missing_model_reports_not_available(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SCORER_BACKEND", "finetuned")
    scorer = FineTunedScorer(
        Settings(agentops_url=None), model_path=tmp_path / "missing.gguf",
    )

    scorer.load()

    assert scorer.health_details() == {
        "model_loaded": False,
        "finetuned": "not_available",
    }


def test_model_load_is_skipped_when_backend_is_not_selected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SCORER_BACKEND", "ollama_base")
    model_path = tmp_path / "model.gguf"
    model_path.touch()

    def fail_factory(**_kwargs: Any) -> FakeModel:
        raise AssertionError("model factory must not be called")

    scorer = FineTunedScorer(
        Settings(agentops_url=None), model_path=model_path, model_factory=fail_factory,
    )
    scorer.load()

    assert scorer.health_details() == {"model_loaded": False, "finetuned": "disabled"}


@pytest.mark.asyncio
async def test_completion_uses_json_schema_and_returns_usage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SCORER_BACKEND", "finetuned")
    model_path = tmp_path / "model.gguf"
    model_path.touch()
    model = FakeModel()
    scorer = FineTunedScorer(
        Settings(agentops_url=None),
        model_path=model_path,
        model_factory=lambda **_kwargs: model,
    )
    scorer.load()

    result = await scorer.complete(
        [{"role": "user", "content": "score"}],
        schema={"type": "object", "required": ["score"]},
    )
    await scorer.aclose()

    assert result.text == '{"score": 3.5}'
    assert result.tokens_in == 12
    assert result.tokens_out == 4
    assert result.model == "model.gguf"
    assert model.kwargs["response_format"] == {
        "type": "json_object",
        "schema": {"type": "object", "required": ["score"]},
    }
    assert model.kwargs["temperature"] == 0.0
    assert model.kwargs["max_tokens"] == 512


@pytest.mark.asyncio
async def test_cancelled_inference_keeps_model_lock_until_thread_finishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SCORER_BACKEND", "finetuned")
    model_path = tmp_path / "model.gguf"
    model_path.touch()

    class BlockingModel(FakeModel):
        def __init__(self) -> None:
            super().__init__()
            self.started = Event()
            self.release = Event()
            self.guard = Lock()
            self.active = 0
            self.max_active = 0

        def create_chat_completion(self, **kwargs: Any) -> dict[str, Any]:
            with self.guard:
                self.active += 1
                self.max_active = max(self.max_active, self.active)
            self.started.set()
            self.release.wait(timeout=5)
            try:
                return super().create_chat_completion(**kwargs)
            finally:
                with self.guard:
                    self.active -= 1

    model = BlockingModel()
    scorer = FineTunedScorer(
        Settings(agentops_url=None),
        model_path=model_path,
        model_factory=lambda **_kwargs: model,
    )
    scorer.load()

    first = asyncio.create_task(scorer.complete(
        [{"role": "user", "content": "first"}], schema={"type": "object"},
    ))
    assert await asyncio.to_thread(model.started.wait, 1)
    first.cancel()
    second = asyncio.create_task(scorer.complete(
        [{"role": "user", "content": "second"}], schema={"type": "object"},
    ))
    await asyncio.sleep(0.05)

    assert model.max_active == 1
    assert model.active == 1
    model.release.set()
    with pytest.raises(asyncio.CancelledError):
        await first
    result = await second
    await scorer.aclose()

    assert result.text == '{"score": 3.5}'
    assert model.max_active == 1
