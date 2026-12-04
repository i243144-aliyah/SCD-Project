"""Database configuration shared by migrations and ingestion."""

from ideacommon.config import load_settings


def database_url() -> str:
    url = load_settings().database_url
    if url is None:
        raise RuntimeError("DATABASE_URL is required")
    return url.get_secret_value().replace("postgresql+psycopg://", "postgresql://", 1)
