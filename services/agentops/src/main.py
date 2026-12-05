"""FastAPI entry point for agentops (M13)."""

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

from .routes.trace import make_router

SERVICE_NAME = "agentops"
MODULE_ID = "M13"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging(SERVICE_NAME)
    yield


def create_app() -> FastAPI:
    settings = load_settings()
    db_url = settings.database_url.get_secret_value() if settings.database_url else None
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
    app.include_router(make_router(db_url))
    return app


app = create_app()
