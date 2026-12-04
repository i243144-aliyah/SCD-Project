"""Internal KB membership check used by the Tool Layer."""

from fastapi import APIRouter
from ideacommon.config import Settings
from ideacommon.sources import CardSourceLookup, KnownCardSources

from ..repositories.card_sources import known_sources


def make_router(settings: Settings) -> APIRouter:
    router = APIRouter()

    @router.post("/card-sources/known")
    async def known(request: CardSourceLookup) -> KnownCardSources:
        return await known_sources(settings.database_url, request)

    return router
