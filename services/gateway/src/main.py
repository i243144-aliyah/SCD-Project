"""FastAPI entry point for gateway."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from ideacommon.config import load_settings
from ideacommon.errors import install_error_handlers
from ideacommon.health import make_health_router
from ideacommon.logging import configure_logging
from ideacommon.metrics import install_metrics
from ideacommon.readiness import redis_ready

from .routes.runs import router
from .services.orchestrator import Orchestrator

SERVICE_NAME = "gateway"
MODULE_ID = "M1"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging(SERVICE_NAME)
    async with httpx.AsyncClient(timeout=15) as http:
        app.state.orchestrator = Orchestrator(load_settings(), http)
        yield


def create_app() -> FastAPI:
    settings = load_settings()
    app = FastAPI(
        title=SERVICE_NAME, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
    )
    origins = [origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()]
    app.add_middleware(
        CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Last-Event-ID"], expose_headers=["X-Run-ID"],
    )
    install_error_handlers(app)
    install_metrics(app)
    app.include_router(
        make_health_router(
            SERVICE_NAME,
            [partial(redis_ready, settings.redis_url)],
            settings=settings,
            module_id=MODULE_ID,
        ),
    )
    app.include_router(router)
    return app


app = create_app()
