"""Run store migrations with one database-wide transaction per invocation."""

from alembic import context
from ideacommon.config import load_settings
from sqlalchemy import text

from services.store.src.repositories.database import VERSION_TABLE, make_engine


def run_migrations() -> None:
    url = load_settings().database_url
    if url is None:
        raise RuntimeError("DATABASE_URL is required")
    engine = make_engine(url)
    try:
        with engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(4432, 2)"))
            connection.execute(text("CREATE SCHEMA IF NOT EXISTS store"))
            context.configure(
                connection=connection, version_table_schema="store", version_table=VERSION_TABLE,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()
