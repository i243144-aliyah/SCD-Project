"""Schema validation and correlation for internal service calls."""

from typing import TypeVar
from uuid import UUID

import httpx
from pydantic import TypeAdapter, ValidationError

from .errors import ServiceError
from .logging import run_id_var

T = TypeVar("T")


class InternalHTTP:
    def __init__(self, service: str, url: str | None, http: httpx.AsyncClient) -> None:
        self.service = service
        self.url = url
        self.http = http

    async def request(
        self, method: str, path: str, *, json: object = None,
        params: dict[str, str] | None = None, run_id: UUID | None = None,
    ) -> httpx.Response:
        if not self.url:
            raise ServiceError(503, f"{self.service}_unavailable", "Internal service unavailable")
        correlation = run_id_var.get()
        headers = {"X-Request-ID": correlation} if correlation is not None else {}
        if run_id is not None:
            headers["X-Run-ID"] = str(run_id)
        try:
            response = await self.http.request(
                method, self.url.rstrip("/") + path, json=json, params=params, headers=headers,
            )
        except httpx.HTTPError:
            raise ServiceError(502, f"{self.service}_unavailable", "Internal service unavailable") from None
        code = response.status_code
        if code in (403, 404, 409, 422, 501):
            messages = {
                403: ("forbidden", "Access denied"), 404: ("not_found", "Record was not found"),
                409: ("already_exists", "Record already exists"),
                422: ("validation_error", "Invalid request"),
                501: ("not_implemented", "This action is not implemented yet"),
            }
            error, message = messages[code]
            raise ServiceError(code, error, message)
        if not response.is_success:
            raise ServiceError(502, f"{self.service}_failed", "Internal service request failed")
        return response

    def parse(self, response: httpx.Response, adapter: TypeAdapter[T]) -> T:
        try:
            return adapter.validate_json(response.content)
        except ValidationError:
            raise ServiceError(502, "invalid_upstream_response", "Invalid internal response") from None
