"""Optional public Product Hunt launch connector."""

from ..services.collection import Collection


async def collect(run: Collection) -> None:
    await run.page("posts", {"first": min(30, run.remaining)}, "launch")
