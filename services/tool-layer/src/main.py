"""FastAPI entry point for the Tool Layer."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

import httpx
from fastapi import FastAPI
from ideacommon.config import load_settings
from ideacommon.errors import install_error_handlers
from ideacommon.health import make_health_router
from ideacommon.logging import configure_logging
from ideacommon.metrics import install_metrics
from ideacommon.readiness import redis_ready
from redis.asyncio import Redis

from .repositories.redis_state import RedisState
from .routes.fetch import router
from .services.fetch import FetchService
from .services.sanitiser import Sanitiser
from .services.transport import Transport
from .source_config import load_patterns, load_sources

SERVICE_NAME = "tool-layer"
MODULE_ID = "M5"


def create_app() -> FastAPI:
    settings = load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        agent = (settings.http_user_agent or "").strip()
        if not agent or not agent.isascii() or not agent.isprintable():
            raise RuntimeError("Set HTTP_USER_AGENT to a clear printable ASCII project identifier")
        if settings.redis_url is None:
            raise RuntimeError("REDIS_URL is required for Tool Layer controls")
        configure_logging(SERVICE_NAME)
        logging.getLogger("httpx").setLevel(logging.WARNING)
        async with (
            Redis.from_url(settings.redis_url.get_secret_value(), decode_responses=True,
                           socket_connect_timeout=2, socket_timeout=2, protocol=2) as redis,
            httpx.AsyncClient(follow_redirects=False, trust_env=False) as http,
        ):
            app.state.fetch_service = FetchService(
                settings, load_sources(), RedisState(redis), Transport(http, agent), Sanitiser(load_patterns()),
            )
            yield

    app = FastAPI(
        title=SERVICE_NAME, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
    )
    install_error_handlers(app)
    install_metrics(app)
    app.include_router(make_health_router(
        SERVICE_NAME, [partial(redis_ready, settings.redis_url)], settings=settings, module_id=MODULE_ID,
    ))
    app.include_router(router)
    return app


app = create_app()
