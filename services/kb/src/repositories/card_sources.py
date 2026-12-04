"""Read-only duplicate lookup for the Scouts ingestion boundary."""

from ideacommon.errors import ServiceError
from ideacommon.sources import CardSourceLookup, KnownCardSources
from psycopg import AsyncConnection, Error, sql
from pydantic import SecretStr


async def known_sources(database: SecretStr | None, request: CardSourceLookup) -> KnownCardSources:
    if not request.items:
        return KnownCardSources(external_ids=[])
    if database is None:
        raise ServiceError(503, "kb_unavailable", "KB database is unavailable")
    dsn = database.get_secret_value().replace("postgresql+psycopg://", "postgresql://", 1)
    try:
        async with (
            await AsyncConnection.connect(dsn, connect_timeout=2, options="-c statement_timeout=3000") as conn,
            conn.cursor() as cursor,
        ):
            await cursor.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'kb' AND table_name = 'card_sources'",
            )
            columns = {str(row[0]) for row in await cursor.fetchall()}
            if not columns:
                # TODO(P14): The ingestion migration will create kb.card_sources.
                return KnownCardSources(external_ids=[])
            source_column = "source" if "source" in columns else "platform"
            if source_column not in columns or "url" not in columns:
                raise ServiceError(503, "kb_unavailable", "KB source lookup schema is unavailable")
            identifier = sql.Identifier("external_id") if "external_id" in columns else sql.SQL("NULL")
            await cursor.execute(
                sql.SQL(
                    "SELECT url, {} FROM kb.card_sources WHERE {} = %s "
                    "AND (url = ANY(%s) OR {} = ANY(%s))",
                ).format(identifier, sql.Identifier(source_column), identifier),
                (request.source, [str(item.url) for item in request.items],
                 [item.external_id for item in request.items]),
            )
            matched = await cursor.fetchall()
    except Error:
        raise ServiceError(503, "kb_unavailable", "KB source lookup failed") from None
    urls = {str(row[0]) for row in matched}
    ids = {str(row[1]) for row in matched if row[1] is not None}
    return KnownCardSources(external_ids=[
        item.external_id for item in request.items
        if item.external_id in ids or str(item.url) in urls
    ])
