"""One Scout run for a CronJob or operator."""

import argparse
import asyncio

from ideacommon.config import load_settings
from ideacommon.scout_tool import scout_tool
from ideacommon.scouts import ScoutRequest, ScoutResult
from pydantic import ValidationError

from .services.scout import Scouts


async def execute(request: ScoutRequest) -> ScoutResult:
    settings = load_settings()
    async with scout_tool(settings) as tool:
        return await Scouts(settings, tool).run(request)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("hn", "github", "devto", "reddit", "producthunt"), required=True)
    parser.add_argument("--mode", choices=("incremental", "backfill"), required=True)
    parser.add_argument("--query")
    parser.add_argument("--since", help="RFC 3339 timestamp")
    parser.add_argument("--limit", type=int, default=18)
    parser.add_argument("--run-id")
    try:
        request = ScoutRequest.model_validate(vars(parser.parse_args(argv)))
    except ValidationError as error:
        parser.error(str(error))
    result = asyncio.run(execute(request))
    print(result.model_dump_json(), flush=True)
    return 1 if result.status == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
