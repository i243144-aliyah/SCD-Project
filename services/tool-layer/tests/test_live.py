"""Opt-in real requests through the Tool Layer transport and normalisation."""

import asyncio
from importlib import import_module
from time import monotonic

import httpx
import pytest
from ideacommon.config import Settings
from ideacommon.sources import FetchRequest

fixtures = import_module("services.tool-layer.tests.test_fetch")


@pytest.mark.integration
@pytest.mark.asyncio
@pytest.mark.parametrize("index", range(5), ids=["hn-firebase", "hn-algolia", "github-repos", "github-issues", "devto"])
async def test_real_public_source(index: int) -> None:
    example = fixtures.EXAMPLES[index]
    async with httpx.AsyncClient(trust_env=False) as client:
        tool = fixtures.service(client, fixtures.Memory(), fixtures.Clock(), Settings(
            github_token=None, agentops_url=None,
        ))
        tool.sleep = asyncio.sleep
        tool.transport.sleep = asyncio.sleep
        tool.clock = monotonic
        result = await tool.fetch(FetchRequest(
            source=example.source, operation=example.operation,
            params=example.params, run_id="p11_live",
        ))
    assert result.items
    print(f"{result.source}.{example.operation}: {len(result.items)} items; {result.items[0].name}")
