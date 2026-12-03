"""Async chat clients, structured output validation and offline replay."""

import asyncio
import hashlib
import json
from collections.abc import Mapping, Sequence
from contextlib import AsyncExitStack
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter
from types import TracebackType
from typing import Any, Self
from uuid import uuid4

import httpx
import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as JSONSchemaValidationError
from pydantic import BaseModel, Field, ValidationError

from . import metrics
from .config import Settings, load_settings
from .logging import run_id_var
from .schemas import Count, Nonnegative
from .tracing import TraceClient

OutputSchema = type[BaseModel] | dict[str, Any]


class LLMInvalidOutput(ValueError):
    """A provider response could not be decoded or did not match the schema."""


class LLMReplayMiss(LookupError):
    """There is no recording for this request."""


class LLMResult(BaseModel):
    text: str
    parsed: Any = None
    tokens_in: Count
    tokens_out: Count
    cost_usd: Nonnegative
    latency_ms: Nonnegative
    model: str
    cache_hit: bool = False


class _Reply(BaseModel):
    text: str
    model: str
    tokens_in: Count = 0
    tokens_out: Count = 0


class _Message(BaseModel):
    content: str


class _OllamaResponse(BaseModel):
    model: str
    message: _Message
    prompt_eval_count: Count = 0
    eval_count: Count = 0


class _OpenAIChoice(BaseModel):
    message: _Message


class _OpenAIUsage(BaseModel):
    prompt_tokens: Count = 0
    completion_tokens: Count = 0


class _OpenAIResponse(BaseModel):
    model: str
    choices: list[_OpenAIChoice] = Field(min_length=1)
    usage: _OpenAIUsage | None = None


class _Price(BaseModel):
    input_per_1k: Nonnegative = 0
    output_per_1k: Nonnegative = 0


def _read_prices(path: Path) -> dict[str, _Price]:
    if path == Path("config/pricing.yaml") and not path.exists():
        path = Path(__file__).with_name("pricing.yaml")
    if not path.is_file():
        raise ValueError(f"LLM pricing file does not exist: {path}")
    prices = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(prices, dict):
        raise TypeError("LLM pricing must be a mapping of model names to prices")
    return {model: _Price.model_validate(price) for model, price in prices.items()}


def _canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _write_recording(path: Path, key: str, reply: _Reply) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(_canonical_json({"key": key, "response": reply.model_dump()}) + "\n")
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def _read_recording(path: Path, key: str) -> _Reply:
    try:
        line = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise LLMReplayMiss(f"No LLM recording for request {key} in {path.parent}") from None
    try:
        record = json.loads(line)
        if record["key"] != key:
            raise ValueError("Recording key mismatch")
        return _Reply.model_validate(record["response"])
    except (ValueError, TypeError, KeyError):
        raise LLMInvalidOutput(f"Invalid LLM recording for request {key}") from None


def _parse_output(text: str, schema: OutputSchema) -> Any:
    try:
        if isinstance(schema, type):
            return schema.model_validate_json(text, strict=True)
        parsed = json.loads(text)
        Draft202012Validator(schema).validate(parsed)
        return parsed
    except (ValueError, JSONSchemaValidationError):
        raise LLMInvalidOutput("LLM response is invalid JSON or does not match the schema") from None


class LLMClient:
    """Use as an async context manager, or call aclose to flush owned traces."""

    def __init__(
        self, settings: Settings | None = None, *, http: httpx.AsyncClient | None = None,
        trace_client: TraceClient | None = None,
    ) -> None:
        self.settings = settings or load_settings()
        self._prices = _read_prices(self.settings.llm_pricing_path)
        self._resources = AsyncExitStack()
        self._http = http if http is not None else httpx.AsyncClient()
        self._traces = (
            trace_client if trace_client is not None else TraceClient(settings=self.settings)
        )
        if http is None:
            self._resources.push_async_callback(self._http.aclose)
        if trace_client is None:
            self._resources.push_async_callback(self._traces.aclose)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._resources.aclose()

    async def complete(
        self, messages: Sequence[Mapping[str, str]], *, schema: OutputSchema | None = None,
        model: str | None = None, temperature: float = 0.0, max_tokens: int = 512,
        run_id: str | None = None, agent: str | None = None,
    ) -> LLMResult:
        selected_model = model or self.settings.llm_model_agent
        selected_run = run_id or run_id_var.get() or f"run_{uuid4().hex}"
        start = perf_counter()
        async with self._traces.trace_step(selected_run, agent or "llm", "llm_call") as trace:
            trace.model = selected_model
            definition = schema.model_json_schema() if isinstance(schema, type) else schema
            request = {
                "model": selected_model, "messages": [dict(message) for message in messages],
                "schema": definition, "temperature": temperature, "max_tokens": max_tokens,
                "seed": 42,
            }
            reply, cache_hit = await self._reply(request)
            price = self._prices.get(reply.model, self._prices.get(selected_model, _Price()))
            cost = (
                reply.tokens_in * price.input_per_1k + reply.tokens_out * price.output_per_1k
            ) / 1000
            trace.model = reply.model
            trace.tokens_in = reply.tokens_in
            trace.tokens_out = reply.tokens_out
            trace.cost_usd = cost
            trace.cache_hit = cache_hit
            metrics.llm_tokens_total.labels(reply.model, "input").inc(reply.tokens_in)
            metrics.llm_tokens_total.labels(reply.model, "output").inc(reply.tokens_out)
            metrics.llm_cost_usd_total.labels(reply.model).inc(cost)
            parsed = _parse_output(reply.text, schema) if schema is not None else None
            return LLMResult(
                text=reply.text, parsed=parsed, tokens_in=reply.tokens_in, tokens_out=reply.tokens_out,
                cost_usd=cost, latency_ms=(perf_counter() - start) * 1000,
                model=reply.model, cache_hit=cache_hit,
            )

    async def _reply(self, request: dict[str, Any]) -> tuple[_Reply, bool]:
        if self.settings.llm_provider != "replay":
            return await self._live(self.settings.llm_provider, request), False

        directory = self.settings.llm_record_dir
        if directory is None:
            raise ValueError("LLM_RECORD_DIR is required for recording or replay")
        key = hashlib.sha256(_canonical_json(request).encode("utf-8")).hexdigest()
        path = directory / f"{key}.jsonl"
        if self.settings.llm_replay_mode == "replay":
            try:
                reply = await asyncio.to_thread(_read_recording, path, key)
            except LLMReplayMiss:
                metrics.cache_misses_total.inc()
                raise
            metrics.cache_hits_total.inc()
            return reply, True
        reply = await self._live(self.settings.llm_record_provider, request)
        await asyncio.to_thread(_write_recording, path, key, reply)
        return reply, False

    async def _live(self, provider: str, request: dict[str, Any]) -> _Reply:
        body = {"model": request["model"], "messages": request["messages"], "stream": False}
        schema = request["schema"]
        headers: dict[str, str] = {}
        if provider == "ollama":
            base_url = self.settings.ollama_base_url
            if not base_url:
                raise ValueError("OLLAMA_BASE_URL is required for Ollama")
            endpoint = "/api/chat"
            body["options"] = {
                "temperature": request["temperature"], "num_predict": request["max_tokens"],
                "seed": request["seed"],
            }
            if schema is not None:
                body["format"] = schema
        else:
            base_url = self.settings.openai_compat_base_url
            if not base_url:
                raise ValueError("OPENAI_COMPAT_BASE_URL is required for OpenAI-compatible chat")
            endpoint = "/chat/completions"
            key = self.settings.openai_compat_api_key
            if key is not None:
                headers["Authorization"] = f"Bearer {key.get_secret_value()}"
            body["temperature"] = request["temperature"]
            body["max_completion_tokens"] = request["max_tokens"]
            body["seed"] = request["seed"]
            if schema is not None:
                body["response_format"] = {
                    "type": "json_schema", "json_schema": {"name": "response", "schema": schema},
                }

        timeout = self.settings.llm_timeout_seconds
        async with asyncio.timeout(timeout):
            response = await self._http.post(
                base_url.rstrip("/") + endpoint, json=body, headers=headers, timeout=timeout,
            )
        response.raise_for_status()
        try:
            if provider == "ollama":
                ollama = _OllamaResponse.model_validate_json(response.content)
                return _Reply(
                    text=ollama.message.content, model=ollama.model,
                    tokens_in=ollama.prompt_eval_count, tokens_out=ollama.eval_count,
                )
            chat = _OpenAIResponse.model_validate_json(response.content)
            usage = chat.usage or _OpenAIUsage()
            return _Reply(
                text=chat.choices[0].message.content, model=chat.model,
                tokens_in=usage.prompt_tokens, tokens_out=usage.completion_tokens,
            )
        except ValidationError:
            raise LLMInvalidOutput("Unexpected LLM provider response") from None
