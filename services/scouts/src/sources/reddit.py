"""Optional public Reddit listing through application OAuth in the Tool Layer."""

from ..services.collection import Collection


async def collect(run: Collection) -> None:
    await run.page("new", {"subreddit": run.request.query or "programming",
                          "limit": min(30, run.remaining)}, "discussion")
