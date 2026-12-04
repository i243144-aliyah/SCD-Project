"""HTTP transport confined to the internal Tool Layer endpoint."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .config import Settings
from .errors import ServiceError
from .sources import FetchRequest, FetchResult, KnownCardSources

T = TypeVar("T", bound=BaseModel)
TOOL_HOSTS = {
    "tool-layer", "tool-layer.idea-validator", "tool-layer.idea-validator.svc",
    "tool-layer.idea-validator.svc.cluster.local",
}


class ScoutTool:
    def __init__(self, url: httpx.URL, client: httpx.AsyncClient) -> None:
        self.url = url
        self.client = client

    async def request(self, payload: FetchRequest, model: type[T]) -> T:
        try:
            response = await self.client.post(self.url, json=payload.model_dump(mode="json"))
        except httpx.HTTPError:
            raise ServiceError(502, "tool_unavailable", "Tool Layer request failed") from None
        if not response.is_success:
            code = "tool_failed"
            try:
                value = response.json()["error"]["code"]
                if isinstance(value, str):
                    code = value
            except (ValueError, KeyError, TypeError):
                pass
            raise ServiceError(response.status_code, code, "Tool Layer rejected request",
                               headers={"Retry-After": response.headers.get("Retry-After", "")})
        try:
            return model.model_validate_json(response.content)
        except ValidationError:
            raise ServiceError(502, "invalid_tool_response", "Invalid Tool Layer response") from None

    async def fetch(self, payload: FetchRequest) -> FetchResult:
        return await self.request(payload, FetchResult)

    async def known(self, payload: FetchRequest) -> KnownCardSources:
        return await self.request(payload, KnownCardSources)


@asynccontextmanager
async def scout_tool(settings: Settings) -> AsyncIterator[ScoutTool]:
    url = httpx.URL(settings.tools_url or "")
    if (url.scheme != "http" or url.host not in TOOL_HOSTS or url.userinfo
            or url.port != 8000 or url.path not in {"", "/"} or url.query or url.fragment):
        raise RuntimeError("TOOLS_URL must name the internal Tool Layer service on port 8000")
    async with httpx.AsyncClient(timeout=35, follow_redirects=False, trust_env=False) as client:
        yield ScoutTool(url.copy_with(path="/fetch"), client)
