from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID

import pytest
from ideacommon.errors import ServiceError
from ideacommon.schemas import Compute, Goal, ProfileUpdate
from ideacommon.store import IdeaVersionCreate, UserCreate
from pydantic import SecretStr

from services.store.src.repositories.store import Entity, Record, StoreRepository, StoreTransaction
from services.store.src.services.store import Store

NOW = datetime(2026, 12, 4, tzinfo=UTC)


class MemoryTransaction(StoreTransaction):
    def __init__(self) -> None:
        self.records: dict[Entity, list[Record]] = {}
        self.locks: list[Entity] = []

    def get(self, entity: Entity, *, lock: bool = False, **filters: object) -> Record | None:
        if lock:
            self.locks.append(entity)
        return next((row for row in self.records.get(entity, [])
                     if all(row.get(key) == value for key, value in filters.items())), None)

    def insert(self, entity: Entity, values: Mapping[str, object]) -> Record:
        record = {"updated_at" if entity == "profiles" else "created_at": NOW} | dict(values)
        self.records.setdefault(entity, []).append(record)
        return record

    def update(self, entity: Entity, values: Mapping[str, object], **filters: object) -> Record | None:
        row = self.get(entity, **filters)  # type: ignore[arg-type]
        if row is not None:
            row.update(values)
        return row

    def last_version(self, idea_id: str) -> int:
        return max(
            (int(row["version"]) for row in self.records.get("idea_versions", [])
             if row["idea_id"] == idea_id), default=0,
        )


class MemoryRepository(StoreRepository):
    def __init__(self) -> None:
        self.tx = MemoryTransaction()

    @contextmanager
    def transaction(self) -> Iterator[StoreTransaction]:
        yield self.tx


def test_version_and_profile_rules() -> None:
    repository = MemoryRepository()
    store = Store(repository)
    user = store.create_user(UserCreate(
        email="Demo@EXAMPLE.test", hash=SecretStr("$2b$12$" + "a" * 53),
    ))
    assert user.email == "demo@example.test"
    assert "hash" not in user.model_dump()
    assert store.user_by_email("DEMO@example.test").hash.startswith("$2b$")
    profile = ProfileUpdate(skills=[], hours_per_week=10, weeks_available=4, team_size=1,
                            compute=Compute.LAPTOP, goal=Goal.PORTFOLIO, interests=[])
    assert store.put_profile(user.id, profile).profile_version == 1
    assert store.put_profile(user.id, profile).profile_version == 2
    idea = UUID(int=2)
    with pytest.raises(ServiceError) as error:
        store.create_version(idea, IdeaVersionCreate(text="test"))
    assert error.value.status_code == 404
    repository.tx.insert("ideas", {"id": str(idea)})
    assert store.create_version(idea, IdeaVersionCreate(text="first")).version == 1
    assert store.create_version(idea, IdeaVersionCreate(text="next")).version == 2
    assert repository.tx.locks == ["users", "users", "ideas", "ideas", "ideas"]
