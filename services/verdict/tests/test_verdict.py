from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
import respx
import yaml
from ideacommon.schemas import Verdict, VerdictLabel, VerdictRequest

from services.verdict.src.config import DEFAULT_CONFIG
from services.verdict.src.main import create_app


@pytest.mark.asyncio
@respx.mock
async def test_worked_example_and_trace(
    monkeypatch: pytest.MonkeyPatch, make_request: Callable[..., VerdictRequest],
) -> None:
    monkeypatch.setenv("AGENTOPS_URL", "http://agentops.test")
    route = respx.post("http://agentops.test/trace").respond(204)
    payload = make_request()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(create_app()), base_url="http://verdict.test",
    ) as client:
        response = await client.post("/verdict", json=payload.model_dump(mode="json"))
        what_if = await client.post("/whatif", json=payload.model_dump(mode="json"))
        config = await client.get("/config")

    assert response.status_code == 200
    verdict = Verdict.model_validate_json(response.content)
    assert (verdict.run_id, verdict.verdict, verdict.score) == (payload.run_id, VerdictLabel.GO, 70.5)
    assert [score.score for score in verdict.scores] == [3.5, 2, 3, 4, 3.5, 4.5]
    assert payload.run_id.encode() in route.calls.last.request.content
    assert what_if.status_code == 200
    assert what_if.json() == [change.model_dump(mode="json") for change in verdict.what_would_make_go]
    assert config.status_code == 200
    assert config.json()["config_hash"] == verdict.versions.config_hash
    assert config.json()["config"]["thresholds"]["T_go"] == 70
    assert verdict.versions.engine_version == "m11@v1"


@pytest.mark.asyncio
@pytest.mark.parametrize(("path", "problem"), [
    ("/verdict", "weights"), ("/verdict", "score"), ("/whatif", "duplicate"),
    ("/whatif", "confidence"), ("/verdict", "missing"),
])
async def test_validation_envelope(
    make_request: Callable[..., VerdictRequest], path: str, problem: str,
) -> None:
    payload = make_request().model_dump(mode="json")
    match problem:
        case "weights":
            payload["goal"] = None
            payload["weights"] = dict.fromkeys([item["dimension"] for item in payload["scores"]], 10)
        case "score":
            payload["scores"][0]["score"] = 5.01
        case "confidence":
            payload["scores"][0]["confidence"] = -0.01
        case "duplicate":
            payload["scores"][0]["dimension"] = payload["scores"][1]["dimension"]
        case "missing":
            payload["scores"][0]["score"] = None
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(create_app()), base_url="http://verdict.test",
    ) as client:
        response = await client.post(path, json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


@pytest.mark.asyncio
async def test_mounted_config_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, make_request: Callable[..., VerdictRequest],
) -> None:
    config = yaml.safe_load(DEFAULT_CONFIG.read_text())
    config["thresholds"]["T_go"] = 75
    path = tmp_path / "verdict.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    monkeypatch.setenv("VERDICT_CONFIG_PATH", str(path))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(create_app()), base_url="http://verdict.test",
    ) as client:
        response = await client.post("/verdict", json=make_request().model_dump(mode="json"))
        settings = (await client.get("/config")).json()
    assert response.json()["verdict"] == "PIVOT"
    assert settings["config"]["thresholds"]["T_go"] == 75
    assert settings["config_hash"] == response.json()["versions"]["config_hash"]
