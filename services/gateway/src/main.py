"""FastAPI entry point for Gateway."""

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from functools import partial

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from ideacommon.config import load_settings
from ideacommon.errors import install_error_handlers
from ideacommon.health import make_health_router
from ideacommon.internal_http import InternalHTTP
from ideacommon.logging import configure_logging
from ideacommon.metrics import install_metrics
from ideacommon.readiness import redis_ready
from redis.asyncio import Redis

from .middleware import RequestContext
from .repositories.redis_state import RedisState
from .routes.runs import router
from .services.auth import Sessions
from .services.gateway import Gateway

SERVICE_NAME = "gateway"
MODULE_ID = "M1"


def create_app() -> FastAPI:
    settings = load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(SERVICE_NAME)
        async with AsyncExitStack() as stack:
            http = await stack.enter_async_context(httpx.AsyncClient(timeout=12))
            redis = None
            if settings.redis_url:
                client = await stack.enter_async_context(Redis.from_url(
                    settings.redis_url.get_secret_value(), decode_responses=True,
                    socket_connect_timeout=2, socket_timeout=18, protocol=2,
                ))
                redis = RedisState(client)
            store = InternalHTTP("store", settings.store_url, http)
            app.state.sessions = Sessions(settings.jwt_secret, store)
            app.state.gateway = Gateway(
                settings, store, InternalHTTP("orchestrator", settings.orchestrator_url, http),
                InternalHTTP("critic", settings.critic_url, http), redis,
            )
            yield

    app = FastAPI(
        title=SERVICE_NAME, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
    )
    install_error_handlers(app)
    install_metrics(app)
    app.add_middleware(RequestContext, settings=settings)
    origins = [origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()]
    app.add_middleware(
        CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Authorization", "Content-Type", "Last-Event-ID"],
        expose_headers=["X-Run-ID", "X-Request-ID", "Retry-After"],
    )
    app.include_router(make_health_router(
        SERVICE_NAME, [partial(redis_ready, settings.redis_url)], settings=settings, module_id=MODULE_ID,
    ))
    app.include_router(router)
    return app


app = create_app()
