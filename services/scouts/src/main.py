"""FastAPI entry point for Scouts."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from ideacommon.config import load_settings
from ideacommon.errors import install_error_handlers
from ideacommon.health import make_health_router
from ideacommon.logging import configure_logging
from ideacommon.metrics import install_metrics
from ideacommon.scout_tool import scout_tool

from .repositories.raw import RawStore
from .routes.scout import router
from .services.metrics import manifest_metrics
from .services.scout import Scouts

SERVICE_NAME = "scouts"
MODULE_ID = "M4"


def create_app() -> FastAPI:
    settings = load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(SERVICE_NAME)
        settings.scout_data_dir.mkdir(parents=True, exist_ok=True)
        async with scout_tool(settings) as tool:
            app.state.scouts = Scouts(settings, tool)
            yield

    app = FastAPI(
        title=SERVICE_NAME, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
    )
    install_error_handlers(app)
    install_metrics(app, lambda: manifest_metrics(RawStore(settings.scout_data_dir)))
    app.include_router(make_health_router(SERVICE_NAME, settings=settings, module_id=MODULE_ID))
    app.include_router(router)
    return app


app = create_app()
