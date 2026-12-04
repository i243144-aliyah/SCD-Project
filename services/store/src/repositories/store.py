"""Relational persistence for Store. Transactions cover complete service operations."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any, Literal, cast

from sqlalchemy import Connection, Engine, Table, delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from . import schema_v1 as tables

Record = dict[str, Any]
Entity = Literal["users", "profiles", "ideas", "idea_versions", "runs", "verdicts",
                 "dimension_scores", "approvals"]
TABLES: dict[Entity, Table] = {
    "users": tables.users, "profiles": tables.profiles, "ideas": tables.ideas,
    "idea_versions": tables.idea_versions, "runs": tables.runs, "verdicts": tables.verdicts,
    "dimension_scores": tables.dimension_scores, "approvals": tables.approvals,
}


class DatabaseUnavailable(Exception):
    pass


class ConstraintViolation(Exception):
    def __init__(self, sqlstate: str | None):
        self.sqlstate = sqlstate


class StoreTransaction:
    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    def get(self, entity: Entity, *, lock: bool = False, **filters: object) -> Record | None:
        statement = select(TABLES[entity]).filter_by(**filters)
        if lock:
            statement = statement.with_for_update()
        row = self.connection.execute(statement).mappings().one_or_none()
        return dict(row) if row is not None else None

    def select_many(self, entity: Entity, *, order: tuple[str, ...], **filters: object) -> list[Record]:
        table = TABLES[entity]
        statement = select(table).filter_by(**filters).order_by(*(table.c[key] for key in order))
        return [dict(row) for row in self.connection.execute(statement).mappings()]

    def insert(self, entity: Entity, values: Mapping[str, object]) -> Record:
        table = TABLES[entity]
        return dict(self.connection.execute(insert(table).values(values).returning(table)).mappings().one())

    def update(self, entity: Entity, values: Mapping[str, object], **filters: object) -> Record | None:
        table = TABLES[entity]
        changes = dict(values)
        if "updated_at" in table.c:
            changes["updated_at"] = func.now()
        if entity == "approvals":
            changes["decided_at"] = func.now()
        statement = update(table).filter_by(**filters).values(changes).returning(table)
        row = self.connection.execute(statement).mappings().one_or_none()
        return dict(row) if row is not None else None

    def last_version(self, idea_id: str) -> int:
        versions = tables.idea_versions
        statement = select(func.coalesce(func.max(versions.c.version), 0)).where(
            versions.c.idea_id == idea_id,
        )
        return cast(int, self.connection.execute(statement).scalar_one())

    def save_dimensions(self, verdict_id: str, scores: list[Record]) -> None:
        table = tables.dimension_scores
        self.connection.execute(delete(table).where(table.c.verdict_id == verdict_id))
        if scores:
            self.connection.execute(insert(table), scores)


class StoreRepository:
    def __init__(self, engine: Engine | None) -> None:
        self.engine = engine

    @contextmanager
    def transaction(self) -> Iterator[StoreTransaction]:
        if self.engine is None:
            raise DatabaseUnavailable
        try:
            with self.engine.begin() as connection:
                yield StoreTransaction(connection)
        except IntegrityError as exc:
            raise ConstraintViolation(getattr(exc.orig, "sqlstate", None)) from None
        except SQLAlchemyError:
            raise DatabaseUnavailable from None
