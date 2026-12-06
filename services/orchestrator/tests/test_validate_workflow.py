import json
from typing import Any, cast
from uuid import UUID

import httpx
import pytest
import respx
from ideacommon.config import Settings

from services.orchestrator.src.services.validate_workflow import ValidateWorkflow


@pytest.mark.asyncio
@pytest.mark.parametrize("persisted", [False, True])
@respx.mock
async def test_verdict_uses_valid_idea_reference(persisted: bool) -> None:
    run_id = UUID("3f13c53a-6728-4fdc-ad3f-c07d630c462e")
    idea_id = UUID("b1e2bb1e-2642-46f2-b44d-1d3eb66dab5c") if persisted else None
    idea_version = 3 if persisted else None
    respx.post("http://validators.test/gate_inputs").respond(200, json={})
    verdict_route = respx.post("http://verdict.test/verdict").respond(
        200, json={"verdict": "GO"},
    )
    settings = cast(Any, Settings)(
        _env_file=None,
        validators_url="http://validators.test",
        verdict_url="http://verdict.test",
    )

    async with httpx.AsyncClient() as http:
        workflow = ValidateWorkflow(
            run_id=run_id,
            idea_text="Test idea",
            profile={"goal": "portfolio"},
            settings=settings,
            http=http,
            idea_id=idea_id,
            idea_version=idea_version,
        )
        await workflow._verdict()

    request = json.loads(verdict_route.calls.last.request.content)
    assert request["idea_id"] == str(idea_id or run_id)
    assert request["version"] == (idea_version if idea_version is not None else 1)


@pytest.mark.asyncio
@respx.mock
async def test_scoring_http_error_fails_workflow() -> None:
    respx.post("http://validators.test/scorers/all/run").respond(503)
    settings = cast(Any, Settings)(_env_file=None, validators_url="http://validators.test")

    async with httpx.AsyncClient() as http:
        workflow = ValidateWorkflow(
            run_id=UUID("3f13c53a-6728-4fdc-ad3f-c07d630c462e"),
            idea_text="Test idea",
            profile={"goal": "portfolio"},
            settings=settings,
            http=http,
        )
        with pytest.raises(httpx.HTTPStatusError):
            await workflow._scoring()


@pytest.mark.asyncio
@respx.mock
async def test_verdict_http_error_fails_workflow() -> None:
    respx.post("http://validators.test/gate_inputs").respond(200, json={})
    respx.post("http://verdict.test/verdict").respond(422)
    settings = cast(Any, Settings)(
        _env_file=None,
        validators_url="http://validators.test",
        verdict_url="http://verdict.test",
    )

    async with httpx.AsyncClient() as http:
        workflow = ValidateWorkflow(
            run_id=UUID("3f13c53a-6728-4fdc-ad3f-c07d630c462e"),
            idea_text="Test idea",
            profile={"goal": "portfolio"},
            settings=settings,
            http=http,
        )
        with pytest.raises(httpx.HTTPStatusError):
            await workflow._verdict()
