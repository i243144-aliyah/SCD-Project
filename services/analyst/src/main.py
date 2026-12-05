"""FastAPI entry point for analyst (M7)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI
from ideacommon.config import load_settings
from ideacommon.errors import install_error_handlers
from ideacommon.health import make_health_router
from ideacommon.logging import configure_logging
from ideacommon.metrics import install_metrics
from ideacommon.readiness import postgres_ready

from .routes.niches import make_router

SERVICE_NAME = "analyst"
MODULE_ID = "M7"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging(SERVICE_NAME)
    yield


def create_app() -> FastAPI:
    settings = load_settings()
    app = FastAPI(
        title=SERVICE_NAME, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
    )
    install_error_handlers(app)
    install_metrics(app)
    app.include_router(
        make_health_router(
            SERVICE_NAME,
            [partial(postgres_ready, settings.database_url)],
            settings=settings,
            module_id=MODULE_ID,
        ),
    )
    app.include_router(make_router(settings))
    return app


app = create_app()
