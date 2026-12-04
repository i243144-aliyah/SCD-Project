"""Run KB migrations under a schema-specific advisory lock."""

import psycopg
from alembic import context
from sqlalchemy import create_engine, text

from jobs.ingestion.ingestion.database import database_url


def migrate() -> None:
    dsn = database_url()
    engine = create_engine("postgresql+psycopg://", creator=lambda: psycopg.connect(dsn))
    try:
        with engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(4432, 6)"))
            connection.execute(text("CREATE SCHEMA IF NOT EXISTS kb"))
            context.configure(
                connection=connection,
                version_table_schema="kb",
                version_table="kb_alembic_version",
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


migrate()
