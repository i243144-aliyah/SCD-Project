"""Recent articles from a rotating set of public dev.to tags."""

from math import ceil

from ..services.collection import Collection

TAGS = ["showdev", "startup", "saas", "productivity", "ai", "webdev"]


async def collect(run: Collection) -> None:
    offset = int(run.started.timestamp() // (12 * 3600)) % len(TAGS)
    tags = [run.request.query] if run.request.query else TAGS[offset:] + TAGS[:offset]
    size = min(30, ceil(run.request.limit / len(tags)))
    days = max(1, min(3650, ceil((run.started - run.since).total_seconds() / 86400)))
    for page in range(1, 101 if run.request.mode == "backfill" else 2):
        remaining = []
        for tag in tags:
            if not run.ready:
                return
            items = await run.page("articles", {"tag": tag, "per_page": size, "page": page, "top": days},
                                   "launch" if tag == "showdev" else "discussion")
            if items is not None and len(items) == size:
                remaining.append(tag)
        tags = remaining
        if not tags:
            return
