import hashlib
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from ideacommon.config import Settings, load_settings
from ideacommon.llm import LLMClient, LLMInvalidOutput, LLMReplayMiss
from ideacommon.tracing import TraceClient
from pydantic import BaseModel

MESSAGES = [{"role": "user", "content": "What is 2+2? Return only the JSON answer."}]
OLLAMA_URL = "http://ollama.test"
MODEL = "qwen2.5:3b-instruct"
JSON_SCHEMA = {"type": "object", "properties": {"answer": {"type": "integer"}}, "required": ["answer"]}


class Answer(BaseModel):
    answer: int


def ollama_response(text: str) -> dict[str, Any]:
    return {"model": MODEL, "message": {"content": text}, "prompt_eval_count": 20, "eval_count": 5}


@pytest.mark.asyncio
@respx.mock
async def test_records_and_replays_by_canonical_key(tmp_path: Path) -> None:
    mock = respx.post(f"{OLLAMA_URL}/api/chat").respond(200, json=ollama_response('{"answer":4}'))
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_provider="replay", llm_replay_mode="record",
        ollama_base_url=OLLAMA_URL, llm_record_dir=tmp_path, agentops_url=None,
    )
    async with LLMClient(settings) as client:
        recorded = await client.complete(MESSAGES, schema=Answer)
    assert recorded.parsed == Answer(answer=4)
    assert not recorded.cache_hit
    assert recorded.cost_usd == pytest.approx(0.000003)
    request = json.loads(mock.calls.last.request.content)
    assert request["stream"] is False
    assert request["format"] == Answer.model_json_schema()
    assert request["options"] == {"temperature": 0.0, "num_predict": 512, "seed": 42}
    canonical = {
        "model": MODEL, "messages": MESSAGES, "schema": Answer.model_json_schema(),
        "temperature": 0.0, "max_tokens": 512, "seed": 42,
    }
    key = hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode(),
    ).hexdigest()
    assert json.loads((tmp_path / f"{key}.jsonl").read_text())["key"] == key
    async with LLMClient(settings.model_copy(update={"llm_replay_mode": "replay"})) as client:
        replayed = await client.complete(
            [{"content": MESSAGES[0]["content"], "role": "user"}], schema=Answer,
        )
        with pytest.raises(LLMReplayMiss, match="No LLM recording for request"):
            await client.complete(MESSAGES, schema=Answer, max_tokens=1)
    assert replayed.cache_hit and replayed.parsed == recorded.parsed
    assert (replayed.tokens_in, replayed.tokens_out) == (20, 5)
    assert mock.call_count == 1


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("output", ["broken", '{"answer":"4"}', "{}"])
async def test_invalid_output_is_traced(output: str) -> None:
    respx.post(f"{OLLAMA_URL}/api/chat").respond(200, json=ollama_response(output))
    route = respx.post("http://agentops.test/trace").respond(200)
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_provider="ollama", ollama_base_url=OLLAMA_URL, agentops_url=None,
    )
    async with (
        TraceClient("http://agentops.test") as trace,
        LLMClient(settings, trace_client=trace) as client,
    ):
        with pytest.raises(LLMInvalidOutput, match="invalid JSON or"):
            await client.complete(MESSAGES, schema=JSON_SCHEMA, run_id="run_1", agent="judge")
    item = json.loads(route.calls.last.request.content)[0]
    assert (item["kind"], item["run_id"], item["agent"]) == ("llm_call", "run_1", "judge")
    assert item["tokens_in"] == 20 and item["error"] == "LLMInvalidOutput"


@pytest.mark.asyncio
@respx.mock
async def test_openai_compatible_request_and_response() -> None:
    route = respx.post("http://compatible.test/v1/chat/completions").respond(200, json={
        "model": MODEL, "choices": [{"message": {"content": '{"answer":4}'}}],
        "usage": {"prompt_tokens": 20, "completion_tokens": 5},
    })
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_provider="openai_compat", openai_compat_base_url="http://compatible.test/v1/",
        agentops_url=None,
    )
    async with LLMClient(settings) as client:
        result = await client.complete(MESSAGES, schema=JSON_SCHEMA, max_tokens=42)
    assert result.parsed == {"answer": 4}
    assert (result.tokens_in, result.tokens_out, result.model) == (20, 5, MODEL)
    body = json.loads(route.calls.last.request.content)
    assert body["max_completion_tokens"] == 42
    assert body["response_format"] == {
        "type": "json_schema", "json_schema": {"name": "response", "schema": JSON_SCHEMA},
    }
    assert route.calls.last.request.extensions["timeout"]["read"] == 180


@pytest.mark.asyncio
@respx.mock
async def test_provider_transport_failure() -> None:
    respx.post(f"{OLLAMA_URL}/api/chat").mock(side_effect=httpx.ReadTimeout("timed out"))
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_provider="ollama", ollama_base_url=OLLAMA_URL, agentops_url=None,
    )
    async with LLMClient(settings) as client:
        with pytest.raises(httpx.ReadTimeout):
            await client.complete(MESSAGES)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_ollama_smoke() -> None:
    settings = load_settings().model_copy(update={"llm_provider": "ollama"})
    async with LLMClient(settings) as client:
        try:
            result = await client.complete(MESSAGES, schema=Answer, model=MODEL)
        except httpx.HTTPStatusError as exc:
            pytest.fail(
                f"Ollama chat returned HTTP {exc.response.status_code} for {MODEL}. "
                f"Response body: {exc.response.text[:1000]!r}",
                pytrace=False,
            )
    parsed = result.parsed
    assert isinstance(parsed, Answer)
    print(f"Ollama parsed result: {parsed.model_dump()}")
    assert parsed.answer == 4
