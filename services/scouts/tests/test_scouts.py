import asyncio
import json
from collections.abc import Awaitable
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path

import httpx
import pytest
from ideacommon.config import Settings
from ideacommon.errors import ServiceError
from ideacommon.scouts import ScoutRequest, ScoutResult
from ideacommon.sources import FetchRequest, FetchResult, KnownCardSources, Source
from pydantic import SecretStr

SCOUTS = import_module("services.scouts.src.services.scout").Scouts
CLI = import_module("services.scouts.src.cli")
ROOT = Path(__file__).resolve().parent
NOW = datetime(2026, 12, 4, 22, 0, tzinfo=UTC)
BASELINE = datetime(2000, 1, 1, tzinfo=UTC)


class RecordedTool:
    def __init__(self) -> None:
        self.requests: list[FetchRequest] = []
        self.fail: set[Source] = set()
        self.fail_after: int | None = None
        self.lookup_ids: set[str] = set()
        self.popular = False

    async def fetch(self, request: FetchRequest) -> FetchResult:
        self.requests.append(request)
        if request.source in self.fail or (
            self.fail_after is not None and len(self.requests) > self.fail_after
        ):
            raise ServiceError(502, "tool_failed", "fixture failure")
        result = FetchResult.model_validate_json((ROOT / "fixtures" / f"{request.source}.json").read_bytes())
        if self.popular:
            items = [item.model_copy(update={"score": 200}) for item in result.items]
            return result.model_copy(update={"items": items})
        return result

    async def known(self, request: FetchRequest) -> KnownCardSources:
        assert request.operation == "known_cards"
        return KnownCardSources(external_ids=sorted(self.lookup_ids))


async def no_sleep(_: float) -> None:
    return


def request(source: Source, **overrides: object) -> ScoutRequest:
    return ScoutRequest.model_validate({
        "source": source, "mode": "incremental", "since": BASELINE, "limit": 6,
    } | overrides)


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["hn", "github", "devto"])
async def test_recorded_plugins_and_idempotency(tmp_path: Path, source: Source) -> None:
    tool = RecordedTool()
    settings = Settings(scout_data_dir=tmp_path, scout_max_pages=12)
    service = SCOUTS(settings, tool, clock=lambda: NOW, sleep=no_sleep)
    first = await service.run(request(source))
    second = await service.run(request(source))
    assert first.added_raw == 1 and first.errors == 0
    assert second.added_raw == 0 and second.skipped > 0
    raw_path = tmp_path / source / "2026-12-04.jsonl"
    records = [json.loads(line) for line in raw_path.read_text().splitlines()]
    assert len(records) == 1
    item = FetchResult.model_validate_json((ROOT / "fixtures" / f"{source}.json").read_bytes()).items[0]
    assert records[0]["external_id"] == item.external_id
    assert records[0]["source"] == source
    assert records[0]["author_public"] is None
    assert records[0]["created_at"]
    assert len((tmp_path / "manifests.jsonl").read_text().splitlines()) == 2
    if source == "hn":
        assert tool.requests[0].params["since"] == BASELINE.isoformat()
        assert {call.params["tags"] for call in tool.requests} == {"story", "ask_hn", "show_hn"}


@pytest.mark.asyncio
async def test_existing_kb_record_is_skipped(tmp_path: Path) -> None:
    tool = RecordedTool()
    fixture = FetchResult.model_validate_json((ROOT / "fixtures/devto.json").read_bytes())
    tool.lookup_ids = {fixture.items[0].external_id or fixture.items[0].id}
    service = SCOUTS(Settings(scout_data_dir=tmp_path), tool, clock=lambda: NOW, sleep=no_sleep)
    result = await service.run(request("devto", query="showdev"))
    assert (result.added_raw, result.skipped, result.errors) == (0, 1, 0)
    assert not list((tmp_path / "devto").glob("*.jsonl"))


@pytest.mark.asyncio
async def test_partial_results_backoff_and_budget(tmp_path: Path) -> None:
    delays = []

    async def sleep(duration: float) -> None:
        delays.append(duration)

    tool = RecordedTool()
    tool.fail_after = 1
    settings = Settings(scout_data_dir=tmp_path, scout_max_pages=4)
    service = SCOUTS(settings, tool, clock=lambda: NOW, sleep=sleep)
    result = await service.run(request("hn", mode="backfill"))
    assert (result.status, result.added_raw, result.errors, result.pages_used) == ("partial", 1, 1, 4)
    assert delays == [0.5, 1.0]
    assert len(list((tmp_path / "hn").glob("*.jsonl"))) == 1


@pytest.mark.asyncio
async def test_circuit_breaker_is_shared_and_isolated(tmp_path: Path) -> None:
    tool = RecordedTool()
    tool.fail = {"hn"}
    settings = Settings(scout_data_dir=tmp_path, scout_failure_threshold=1)
    service = SCOUTS(settings, tool, clock=lambda: NOW, sleep=no_sleep)
    failed = await service.run(request("hn"))
    second_process = SCOUTS(settings, tool, clock=lambda: NOW, sleep=no_sleep)
    blocked = await second_process.run(request("hn"))
    succeeded = await second_process.run(request("github"))
    assert failed.status == "failed" and failed.errors == 1
    assert blocked.status == "circuit_open" and blocked.pages_used == 0
    assert succeeded.added_raw == 1


@pytest.mark.asyncio
async def test_github_issues_require_popularity_and_remaining_budget(tmp_path: Path) -> None:
    for cap in (1, 3):
        tool = RecordedTool()
        tool.popular = True
        service = SCOUTS(Settings(scout_data_dir=tmp_path / str(cap), scout_max_pages=cap),
                         tool, clock=lambda: NOW, sleep=no_sleep)
        result = await service.run(request("github"))
        assert result.pages_used <= cap
        operations = {item.operation for item in tool.requests}
        assert ("search_issues" in operations) == (cap > 1)


@pytest.mark.asyncio
async def test_optional_sources_are_disabled(tmp_path: Path) -> None:
    tool = RecordedTool()
    settings = Settings(scout_data_dir=tmp_path, reddit_client_id=None, reddit_client_secret=None,
                        producthunt_token=SecretStr(""))
    service = SCOUTS(settings, tool, clock=lambda: NOW, sleep=no_sleep)
    for source in ("reddit", "producthunt"):
        result = await service.run(request(source))
        assert result.status == "source_disabled" and result.pages_used == 0
    assert not tool.requests


@pytest.mark.asyncio
async def test_on_demand_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCOUT_DATA_DIR", str(tmp_path))
    app = import_module("services.scouts.src.main").create_app()
    tool = RecordedTool()
    app.state.scouts = SCOUTS(Settings(scout_data_dir=tmp_path), tool, clock=lambda: NOW, sleep=no_sleep)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://scouts.test") as client:
        response = await client.post("/scout", json={
            "source": "devto", "mode": "incremental", "query": "showdev", "since": BASELINE.isoformat(),
        })
        assert response.status_code == 200
        assert response.json()["added_raw"] == 1
        invalid = await client.post("/scout", json={"source": "other", "mode": "incremental"})
        assert invalid.status_code == 422
        tool.fail.add("github")
        failed = await client.post("/scout", json={"source": "github", "mode": "incremental"})
        assert failed.json()["errors"] == 1
        metrics = await client.get("/metrics")
        assert 'scout_errors_total{source="github"} 1.0' in metrics.text


def test_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    async def execute(payload: ScoutRequest) -> ScoutResult:
        result = await SCOUTS(Settings(scout_data_dir=tmp_path), RecordedTool(), clock=lambda: NOW,
                              sleep=no_sleep).run(payload)
        return ScoutResult.model_validate(result)

    monkeypatch.setattr(CLI, "execute", execute)
    assert CLI.main(["--source", "hn", "--mode", "backfill", "--limit", "1", "--since", BASELINE.isoformat()]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["added_raw"] == summary["pages_used"] == 1


@pytest.mark.asyncio
async def test_parallel_runs_do_not_duplicate_jsonl(tmp_path: Path) -> None:
    service = SCOUTS(Settings(scout_data_dir=tmp_path), RecordedTool(), clock=lambda: NOW, sleep=no_sleep)
    calls: list[Awaitable[ScoutResult]] = [service.run(request("devto", query="showdev")) for _ in range(2)]
    results = await asyncio.gather(*calls)
    assert sorted(item.added_raw for item in results) == [0, 1]
    assert len((tmp_path / "devto" / "2026-12-04.jsonl").read_text().splitlines()) == 1
