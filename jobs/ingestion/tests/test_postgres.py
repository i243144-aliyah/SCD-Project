"""Use a disposable Postgres database for migrations, idempotency and restore."""

import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from jobs.ingestion.ingestion.pipeline import ingest
from jobs.ingestion.ingestion.snapshot import export_rows, restore_rows


@pytest.mark.integration
def test_migration_ingestion_and_snapshot(tmp_path: Path) -> None:
    dsn = os.environ["KB_TEST_ADMIN_DSN"]
    db = f"kb_test_{uuid4().hex}"
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db)))
        test_dsn = make_conninfo(dsn, dbname=db)
        env = dict(os.environ, DATABASE_URL=test_dsn)
        migrate = [sys.executable, "-m", "alembic", "-c", "services/kb/alembic.ini"]
        try:
            with psycopg.connect(test_dsn) as conn:
                conn.execute("CREATE EXTENSION vector")
            subprocess.run([*migrate, "upgrade", "head"], env=env, check=True, timeout=30)
            source = tmp_path / "hn"
            source.mkdir()
            records = [
                {
                    "source": "hn",
                    "external_id": str(number),
                    "title": "Offline planning tools",
                    "text": "I wish it handled files. " + "word " * 140,
                    "kind": "launch",
                    "url": url,
                }
                for number, url in enumerate(
                    [
                        "https://example.com/a",
                        "https://example.com/a?utm_source=hn",
                        "https://example.com/b",
                    ]
                )
            ]
            (source / "2026-12-01.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in records)
            )
            with psycopg.connect(test_dsn, autocommit=True) as conn:

                def fake_vectors(texts: list[str]) -> list[list[float]]:
                    return [[1.0] + [0.0] * 383 for _ in texts]

                stats = ingest(conn, tmp_path, fake_vectors)["hn"]
                assert stats.added == 1
                assert stats.drops == {"same_url": 1, "near_duplicate": 1}
                second = ingest(conn, tmp_path, fake_vectors)["hn"]
                assert second.added == second.embedded == 0
                assert conn.execute(
                    "SELECT count(*) FROM kb.chunks JOIN kb.cards ON card_id=id "
                    "WHERE chunk_id ~ '^card_[0-9a-f]{8}#c[0-9]+$'",
                ).fetchone() == (2,)
                with conn.transaction():
                    snapshot = list(export_rows(conn))
                assert all('"embedding"' not in line for line in snapshot)
                conn.execute("TRUNCATE kb.cards CASCADE")
                with conn.transaction():
                    assert restore_rows(conn, snapshot, fake_vectors) == {
                        "cards": 1,
                        "card_sources": 3,
                        "chunks": 2,
                    }
            subprocess.run([*migrate, "downgrade", "base"], env=env, check=True, timeout=30)
            with psycopg.connect(test_dsn) as conn:
                assert conn.execute("SELECT to_regclass('kb.cards')").fetchone() == (None,)
            subprocess.run([*migrate, "upgrade", "head"], env=env, check=True, timeout=30)
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(db)))
