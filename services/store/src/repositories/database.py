"""Store database engine and migration readiness."""

from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

REVISION = "0001_store"
VERSION_TABLE = "store_alembic_version"


def make_engine(url: SecretStr) -> Engine:
    address = url.get_secret_value().replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(
        address, connect_args={"connect_timeout": 2}, pool_pre_ping=True, hide_parameters=True,
    )


def postgres_ready(engine: Engine | None) -> bool:
    if engine is None:
        return False
    try:
        with engine.connect() as connection:
            revisions = connection.execute(
                text(f"SELECT version_num FROM store.{VERSION_TABLE}"),
            ).scalars().all()
            return revisions == [REVISION]
    except SQLAlchemyError:
        return False
