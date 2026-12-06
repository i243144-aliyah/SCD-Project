"""FastAPI entry point for scorer."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from ideacommon.config import load_settings
from ideacommon.errors import install_error_handlers
from ideacommon.health import make_health_router
from ideacommon.logging import configure_logging
from ideacommon.metrics import install_metrics

from .services.finetuned import FineTunedScorer
from .services.rubrics import load_rubrics

SERVICE_NAME = "scorer"
MODULE_ID = "M10"


def create_app() -> FastAPI:
    settings = load_settings()
    finetuned = FineTunedScorer(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(SERVICE_NAME)
        load_rubrics()
        finetuned.load()
        yield
        await finetuned.aclose()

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
        make_health_router(
            SERVICE_NAME,
            settings=settings,
            module_id=MODULE_ID,
            readiness_details=finetuned.health_details,
        ),
    )
    app.state.finetuned = finetuned

    from .routes.score import router as score_router

    app.include_router(score_router)

    return app


app = create_app()
