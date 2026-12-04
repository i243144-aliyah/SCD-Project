"""FastAPI entry point for store."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI
from ideacommon.config import load_settings
from ideacommon.errors import install_error_handlers
from ideacommon.health import make_health_router
from ideacommon.logging import configure_logging
from ideacommon.metrics import install_metrics
from ideacommon.readiness import redis_ready
from redis import Redis

from .repositories.cache import RedisCache
from .repositories.database import make_engine, postgres_ready
from .repositories.store import StoreRepository
from .routes.store import make_router
from .services.cache import Cache
from .services.store import Store

SERVICE_NAME = "store"
MODULE_ID = "M2"


def create_app() -> FastAPI:
    settings = load_settings()
    engine = make_engine(settings.database_url) if settings.database_url else None
    redis = Redis.from_url(
        settings.redis_url.get_secret_value(), decode_responses=True,
        socket_connect_timeout=2, socket_timeout=2,
    ) if settings.redis_url else None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(SERVICE_NAME)
        try:
            yield
        finally:
            if redis is not None:
                redis.close()
            if engine is not None:
                engine.dispose()

    app = FastAPI(
        title=SERVICE_NAME, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
    )
    install_error_handlers(app)
    install_metrics(app)
    app.include_router(
        make_health_router(
            SERVICE_NAME,
            [partial(postgres_ready, engine), partial(redis_ready, settings.redis_url)],
            settings=settings,
            module_id=MODULE_ID,
        ),
    )
    app.include_router(make_router(
        Store(StoreRepository(engine)),
        Cache(RedisCache(redis), settings.store_verdict_ttl, settings.store_retrieval_ttl),
    ))
    return app


app = create_app()
