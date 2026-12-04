import httpx
import pytest
import respx
from ideacommon.config import Settings
from ideacommon.errors import ServiceError
from ideacommon.gateway import ValidateInput
from ideacommon.internal_http import InternalHTTP

from services.gateway.src.services.gateway import Gateway


@pytest.mark.asyncio
@respx.mock
async def test_optional_guard_fails_closed() -> None:
    route = respx.post("http://critic.test/guard/input").respond(200, json={"allowed": False})
    payload = ValidateInput(title="Title", idea_text="Idea")
    async with httpx.AsyncClient() as http:
        critic = InternalHTTP("critic", "http://critic.test", http)
        settings = Settings(input_guard_enabled=False)
        controller = Gateway(settings, critic, critic, critic, None)
        await controller.guard(payload)
        assert route.call_count == 0
        settings.input_guard_enabled = True
        with pytest.raises(ServiceError) as blocked:
            await controller.guard(payload)
        assert blocked.value.status_code == 422
        route.mock(side_effect=httpx.ConnectError("unreachable"))
        with pytest.raises(ServiceError) as unavailable:
            await controller.guard(payload)
        assert unavailable.value.status_code == 503
