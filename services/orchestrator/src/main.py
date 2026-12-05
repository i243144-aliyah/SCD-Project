"""FastAPI entry point for orchestrator."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from ideacommon.config import load_settings
from ideacommon.errors import install_error_handlers
from ideacommon.health import make_health_router
from ideacommon.logging import configure_logging
from ideacommon.metrics import install_metrics
from redis.asyncio import Redis

from .repositories.events import StreamEvents
from .routes.challenge import router as challenge_router
from .routes.runs import router
from .services.runs import Runs

SERVICE_NAME = "orchestrator"
MODULE_ID = "M3"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging(SERVICE_NAME)
    settings = load_settings()
    if settings.redis_url is None:
        yield
        return
    async with (
        Redis.from_url(
            settings.redis_url.get_secret_value(), decode_responses=True, protocol=2,
        ) as redis,
        httpx.AsyncClient(timeout=10) as http,
    ):
        app.state.runs = Runs(settings, StreamEvents(redis), http, redis)
        yield


def create_app() -> FastAPI:
    settings = load_settings()
    app = FastAPI(
        title=SERVICE_NAME,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    install_error_handlers(app)
    install_metrics(app)
    app.include_router(
        make_health_router(SERVICE_NAME, settings=settings, module_id=MODULE_ID),
    )
    app.include_router(router)
    app.include_router(challenge_router)
    return app


app = create_app()
