"""Run ingestion or stream a snapshot using the configured PostgreSQL database."""

import argparse
import json
import os
import resource
import sys
from pathlib import Path
from time import monotonic

import psycopg

from .database import database_url
from .embeddings import LocalEncoder
from .pipeline import ingest
from .snapshot import export_rows, restore_rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("ingest", "export", "restore"))
    parser.add_argument(
        "--raw-dir", type=Path, default=Path(os.getenv("SCOUT_DATA_DIR", "/data/raw"))
    )
    args = parser.parse_args()
    started = monotonic()
    result: dict[str, object]
    with psycopg.connect(database_url(), connect_timeout=10) as conn:
        if args.command == "export":
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            for line in export_rows(conn):
                print(line)
            return
        if args.command == "restore":
            result = dict(restore_rows(conn, sys.stdin, LocalEncoder()))
        else:
            result = {
                source: {
                    "added": stats.added,
                    "embedded": stats.embedded,
                    "drops": dict(stats.drops),
                }
                for source, stats in ingest(conn, args.raw_dir, LocalEncoder()).items()
            }
    print(json.dumps(result))
    print(
        json.dumps(
            {
                "elapsed_seconds": round(monotonic() - started, 2),
                "peak_rss_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
            }
        )
    )


if __name__ == "__main__":
    main()
