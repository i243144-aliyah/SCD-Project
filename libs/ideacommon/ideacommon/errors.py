"""FastAPI exception handlers with a consistent JSON envelope."""

from collections.abc import Mapping
from http import HTTPStatus
from typing import cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, JsonValue
from starlette.exceptions import HTTPException


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, JsonValue] = Field(default_factory=dict)


class ErrorEnvelope(BaseModel):
    error: ErrorBody


class ServiceError(Exception):
    def __init__(
        self, status_code: int, code: str, message: str,
        details: dict[str, JsonValue] | None = None, *, headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.headers = headers
        self.body = ErrorBody(code=code, message=message, details=details or {})


def _response(
    status: int, error: ErrorBody, headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(ErrorEnvelope(error=error).model_dump(mode="json"), status, headers)


async def _service_error(request: Request, exception: Exception) -> JSONResponse:
    exc = cast(ServiceError, exception)
    return _response(exc.status_code, exc.body, exc.headers)


async def _http_error(request: Request, exception: Exception) -> JSONResponse:
    exc = cast(HTTPException, exception)
    try:
        status = HTTPStatus(exc.status_code)
        code, message = status.name.lower(), status.phrase
    except ValueError:
        code, message = "http_error", "HTTP error"
    if isinstance(exc.detail, str):
        message = exc.detail
    return _response(exc.status_code, ErrorBody(code=code, message=message), exc.headers)


async def _validation_error(request: Request, exception: Exception) -> JSONResponse:
    exc = cast(RequestValidationError, exception)
    issues: list[JsonValue] = [
        {"location": list(issue["loc"]), "type": issue["type"]}
        for issue in exc.errors()
    ]
    return _response(422, ErrorBody(
        code="validation_error", message="Invalid request", details={"issues": issues},
    ))


async def _internal_error(request: Request, exc: Exception) -> JSONResponse:
    return _response(500, ErrorBody(code="internal_error", message="Internal server error"))


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ServiceError, _service_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(Exception, _internal_error)
