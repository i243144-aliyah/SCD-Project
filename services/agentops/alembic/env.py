"""Run ops migrations under a schema-specific advisory lock."""

import psycopg
from alembic import context
from ideacommon.config import load_settings
from sqlalchemy import create_engine, text


def migrate() -> None:
    settings = load_settings()
    assert settings.database_url is not None, "DATABASE_URL required for migrations"
    dsn = settings.database_url.get_secret_value().replace("postgresql+psycopg://", "postgresql://", 1)
    engine = create_engine("postgresql+psycopg://", creator=lambda: psycopg.connect(dsn))
    try:
        with engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(4432, 13)"))
            connection.execute(text("CREATE SCHEMA IF NOT EXISTS ops"))
            context.configure(
                connection=connection,
                version_table_schema="ops",
                version_table="ops_alembic_version",
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


migrate()
