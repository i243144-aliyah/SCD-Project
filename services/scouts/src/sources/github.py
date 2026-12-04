"""Recent repositories and feature requests in popular public repositories."""

import re
from urllib.parse import urlsplit

from ..services.collection import Collection

POPULAR_STARS = 100
REPOSITORY = re.compile(r"/(?:repos/)?([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/?")


async def collect(run: Collection) -> None:
    query = run.request.query or "topic:developer-tools"
    since = run.since.date().isoformat()
    # Leave room for feature requests when repositories are popular and the run is large enough.
    size = min(30, max(1, run.request.limit * 2 // 3))
    popular: set[str] = set()
    for page in range(1, 101):
        if not run.ready:
            return
        items = await run.page("search_repos", {
            "q": f"{query} created:>={since}", "per_page": size, "page": page,
        }, "launch")
        for item in items or []:
            repo = REPOSITORY.fullmatch(urlsplit(str(item.url)).path)
            if run.ready and repo and (item.score or 0) >= POPULAR_STARS and repo[1] not in popular:
                popular.add(repo[1])
                for label in ("enhancement", "feature-request"):
                    if not run.ready:
                        return
                    await run.page("search_issues", {
                        "q": f"repo:{repo[1]} is:issue label:{label} created:>={since}",
                        "per_page": min(30, run.remaining),
                    }, "complaint")
        if run.request.mode == "incremental" or not items or len(items) < size:
            return
