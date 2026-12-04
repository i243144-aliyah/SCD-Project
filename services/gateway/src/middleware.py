"""Request envelopes, bounded request bodies, and safe correlation."""

import logging
import re
from time import perf_counter
from uuid import UUID, uuid4

from ideacommon.config import Settings
from ideacommon.errors import ErrorBody, ErrorEnvelope
from ideacommon.logging import run_id_var
from ideacommon.schemas import TraceRecord
from ideacommon.tracing import TraceClient
from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY = 64 * 1024
RUN_PATH = re.compile(r"^/runs/([0-9a-fA-F-]{36})(?:/|$)")
logger = logging.getLogger(__name__)
OPERATIONAL = {"/health", "/ready", "/meta", "/metrics"}


class RequestContext:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.settings = settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = perf_counter()
        request_id = uuid4()
        state = scope.setdefault("state", {})
        match = RUN_PATH.match(scope["path"])
        if match is not None:
            try:
                state["run_id"] = str(UUID(match[1]))
            except ValueError:
                pass
        token = run_id_var.set(state.get("run_id", str(request_id)))
        status = 500
        started_response = False

        async def secured(message: Message) -> None:
            nonlocal status, started_response
            if message["type"] == "http.response.start":
                started_response = True
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = str(request_id)
                if "run_id" in state:
                    headers["X-Run-ID"] = state["run_id"]
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers.setdefault("Cache-Control", "no-store")
            await send(message)

        async def error(code: int, reason: str, message: str) -> None:
            response = JSONResponse(
                ErrorEnvelope(error=ErrorBody(code=reason, message=message)).model_dump(), code,
            )
            await response(scope, receive, secured)

        try:
            body = bytearray()
            while True:
                chunk = await receive()
                if chunk["type"] == "http.disconnect":
                    return
                data = chunk.get("body", b"")
                if len(body) + len(data) > MAX_BODY:
                    await error(413, "request_too_large", "Request body exceeds 64 KB")
                    return
                body.extend(data)
                if not chunk.get("more_body"):
                    break
            replayed = False

            async def replay() -> Message:
                nonlocal replayed
                if replayed:
                    return await receive()
                replayed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            await self.app(scope, replay, secured)
        except Exception:  # noqa: BLE001 - prevent untrusted input from reaching exception logs.
            if not started_response:
                await error(500, "internal_error", "Internal server error")
            else:
                logger.warning("Gateway response interrupted")
        finally:
            run_id = state.get("run_id", str(request_id))
            run_id_var.set(run_id)
            try:
                if scope["path"] not in OPERATIONAL:
                    logger.info("Gateway request completed with HTTP %s", status)
                    if self.settings.agentops_url is not None:
                        trace = TraceRecord(
                            run_id=run_id, step_id=1 if "run_id" in state and scope["path"] in (
                                "/validate", "/discover",
                            ) else (request_id.int % 2**31) + 1,
                            agent="gateway", kind="tool_call",
                            input={"method": scope["method"], "request_id": str(request_id)},
                            output={"status": status}, latency_ms=(perf_counter() - started) * 1000,
                        )
                        async with TraceClient(settings=self.settings) as traces:
                            await traces.record(trace)
            finally:
                run_id_var.reset(token)
