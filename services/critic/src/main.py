"""FastAPI entry point for critic."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from ideacommon.config import load_settings
from ideacommon.errors import install_error_handlers
from ideacommon.health import make_health_router
from ideacommon.logging import configure_logging
from ideacommon.metrics import install_metrics

SERVICE_NAME = "critic"
MODULE_ID = "M12"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging(SERVICE_NAME)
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

    from .routes.budget import router as budget_router
    from .routes.check import router as check_router
    from .routes.guard import router as guard_router
    from .routes.objections import router as objections_router

    app.include_router(check_router)
    app.include_router(guard_router)
    app.include_router(objections_router)
    app.include_router(budget_router)

    return app


app = create_app()
