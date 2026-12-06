"""CPU GGUF scorer using llama-cpp-python."""

from __future__ import annotations

import asyncio
import importlib
import logging
import os
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from time import perf_counter
from typing import Any, Protocol, cast
from uuid import uuid4

from ideacommon.config import Settings
from ideacommon.llm import LLMInvalidOutput, LLMResult
from ideacommon.logging import run_id_var
from ideacommon.tracing import TraceClient

logger = logging.getLogger(__name__)


class ChatModel(Protocol):
    def create_chat_completion(
        self,
        *,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
        response_format: dict[str, Any],
    ) -> dict[str, Any]: ...


ModelFactory = Callable[..., ChatModel]


class FineTunedScorer:
    def __init__(
        self,
        settings: Settings,
        model_path: Path | None = None,
        model_factory: ModelFactory | None = None,
    ) -> None:
        self.settings = settings
        self.model_path = model_path or Path(
            os.environ.get("SCORER_MODEL_PATH", "/models/scorer.gguf"),
        )
        self._model_factory = model_factory
        self._model: ChatModel | None = None
        self._lock = asyncio.Lock()
        self._trace = TraceClient(settings=settings)
        self._status = "disabled"

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def load(self) -> None:
        if os.environ.get("SCORER_BACKEND", "ollama_base") != "finetuned":
            self._status = "disabled"
            return
        if not self.model_path.is_file():
            self._status = "not_available"
            logger.warning("Fine-tuned model is missing: %s", self.model_path)
            return
        try:
            if self._model_factory is None:
                factory = cast(
                    ModelFactory,
                    importlib.import_module("llama_cpp").Llama,
                )
            else:
                factory = self._model_factory
            model = factory(
                model_path=str(self.model_path),
                n_ctx=4096,
                n_threads=max(1, min(4, os.cpu_count() or 1)),
                verbose=False,
            )
        except (ImportError, OSError, RuntimeError, TypeError, ValueError):
            self._status = "not_available"
            logger.exception("Fine-tuned model could not be loaded")
            return
        self._model = model
        self._status = "loaded"
        logger.info("Fine-tuned model loaded from %s", self.model_path)

    def health_details(self) -> dict[str, Any]:
        return {
            "model_loaded": self.loaded,
            "finetuned": self._status,
        }

    async def complete(
        self,
        messages: Sequence[Mapping[str, str]],
        *,
        schema: dict[str, Any],
        temperature: float = 0.0,
        max_tokens: int = 512,
    ) -> LLMResult:
        model = self._model
        if model is None:
            raise RuntimeError("Fine-tuned model is not available")

        prompt = [dict(message) for message in messages]
        async with self._lock:
            try:
                async with self._trace.trace_step(
                    run_id_var.get() or f"scorer-{uuid4().hex}",
                    "scorer",
                    "llm_call",
                ) as trace:
                    trace.model = self.model_path.name
                    started = perf_counter()
                    inference = asyncio.create_task(
                        asyncio.to_thread(
                            model.create_chat_completion,
                            messages=prompt,
                            temperature=temperature,
                            max_tokens=max_tokens,
                            response_format={"type": "json_object", "schema": schema},
                        ),
                    )
                    try:
                        response = await asyncio.shield(inference)
                    except asyncio.CancelledError:
                        try:
                            await asyncio.shield(inference)
                        except Exception:
                            logger.exception(
                                "Fine-tuned inference failed after request cancellation",
                            )
                        raise
                    text, tokens_in, tokens_out = self._response_values(response)
                    trace.tokens_in = tokens_in
                    trace.tokens_out = tokens_out
                    trace.output = {"model": self.model_path.name}
                    return LLMResult(
                        text=text,
                        tokens_in=tokens_in,
                        tokens_out=tokens_out,
                        cost_usd=0.0,
                        latency_ms=(perf_counter() - started) * 1000,
                        model=self.model_path.name,
                    )
            finally:
                await self._trace.flush()

    @staticmethod
    def _response_values(response: dict[str, Any]) -> tuple[str, int, int]:
        choices = response.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise LLMInvalidOutput("Fine-tuned model returned no choices")
        message = choices[0].get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise LLMInvalidOutput("Fine-tuned model returned no message content")
        usage = response.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        tokens_in = usage.get("prompt_tokens", 0)
        tokens_out = usage.get("completion_tokens", 0)
        if not isinstance(tokens_in, int) or not isinstance(tokens_out, int):
            raise LLMInvalidOutput("Fine-tuned model returned invalid token counts")
        return message["content"], tokens_in, tokens_out

    async def aclose(self) -> None:
        await self._trace.aclose()
