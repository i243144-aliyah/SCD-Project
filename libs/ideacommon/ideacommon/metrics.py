"""Prometheus collectors and request instrumentation."""

from collections.abc import Callable
from time import perf_counter

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Message, Receive, Scope, Send

http_requests_total = Counter(
    "http_requests_total", "HTTP requests", ["method", "route", "status"],
)
http_request_seconds = Histogram(
    "http_request_seconds", "HTTP request duration", ["method", "route"],
)
llm_tokens_total = Counter("llm_tokens_total", "LLM tokens", ["model", "direction"])
llm_cost_usd_total = Counter("llm_cost_usd_total", "Notional LLM cost in USD", ["model"])
cache_hits_total = Counter("cache_hits_total", "Cache hits")
cache_misses_total = Counter("cache_misses_total", "Cache misses")
fallbacks_total = Counter("fallbacks_total", "Fallbacks")
approvals_total = Counter("approvals_total", "Approval requests")
injections_blocked_total = Counter("injections_blocked_total", "Injections blocked")


class PrometheusMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] == "/metrics":
            await self.app(scope, receive, send)
            return

        start = perf_counter()
        status = 500

        async def capture_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture_status)
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            method = scope["method"]
            http_requests_total.labels(method, route, str(status)).inc()
            http_request_seconds.labels(method, route).observe(perf_counter() - start)


def install_metrics(app: FastAPI, extra_metrics: Callable[[], bytes] | None = None) -> None:
    app.add_middleware(PrometheusMiddleware)

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        payload = generate_latest()
        if extra_metrics is not None:
            payload += await run_in_threadpool(extra_metrics)
        return Response(payload, headers={"Content-Type": CONTENT_TYPE_LATEST})
