"""Rolling-window Hacker News discovery through Algolia."""

from math import ceil

from ideacommon.scouts import ItemKind

from ..services.collection import Collection


async def collect(run: Collection) -> None:
    queries: list[tuple[str, str, ItemKind]] = [
        ("show_hn", "", "launch"),
        ("ask_hn", "alternative", "complaint"),
        ("story", "launch", "launch"),
        ("story", "alternative to", "complaint"),
    ]
    if run.request.query:
        queries = [("story", run.request.query, "discussion")]
    size = min(30, ceil(run.request.limit / len(queries)))
    for page in range(101 if run.request.mode == "backfill" else 1):
        remaining = []
        for tag, query, kind in queries:
            if not run.ready:
                return
            items = await run.page("search_by_date", {
                "tags": tag, "query": query, "hits_per_page": size, "page": page,
                "since": run.since.isoformat(),
            }, kind)
            if items is not None and len(items) == size:
                remaining.append((tag, query, kind))
        queries = remaining
        if not queries:
            return
