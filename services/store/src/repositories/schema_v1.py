"""Initial Store schema. Keep this revision frozen when adding future migrations."""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

metadata = MetaData(schema="store")


def identifier(name: str = "id") -> Column[str]:
    return Column(name, UUID(as_uuid=False), primary_key=True)


def created() -> Column[datetime]:
    return Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now())


def updated() -> Column[datetime]:
    return Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now())


users = Table(
    "users", metadata, identifier(), Column("email", String(254), nullable=False, unique=True),
    Column("hash", Text, nullable=False), created(),
)
profiles = Table(
    "profiles", metadata,
    Column("user_id", UUID(as_uuid=False), ForeignKey("store.users.id"), primary_key=True),
    Column("skills", JSONB, nullable=False), Column("hours_per_week", Double, nullable=False),
    Column("weeks_available", Integer, nullable=False), Column("team_size", Integer, nullable=False),
    Column("compute", String(20), nullable=False), Column("goal", String(20), nullable=False),
    Column("interests", JSONB, nullable=False), Column("profile_version", Integer, nullable=False),
    updated(),
    CheckConstraint("hours_per_week >= 0 AND weeks_available >= 0 AND team_size >= 1"),
    CheckConstraint("profile_version >= 1"),
)
ideas = Table(
    "ideas", metadata, identifier(),
    Column("user_id", UUID(as_uuid=False), ForeignKey("store.users.id"), nullable=False),
    Column("title", Text, nullable=False), Column("source", String(12), nullable=False),
    Column("niche", Text), created(), CheckConstraint("source IN ('own', 'generated')"),
    UniqueConstraint("id", "user_id"),
    Index("ix_ideas_user_created", "user_id", "created_at"),
)
idea_versions = Table(
    "idea_versions", metadata,
    Column("idea_id", UUID(as_uuid=False), ForeignKey("store.ideas.id"), primary_key=True),
    Column("version", Integer, primary_key=True), Column("text", Text, nullable=False),
    created(), Column("change_note", Text), CheckConstraint("version >= 1"),
)
runs = Table(
    "runs", metadata, identifier(),
    Column("user_id", UUID(as_uuid=False), ForeignKey("store.users.id"), nullable=False),
    Column("idea_id", UUID(as_uuid=False)), Column("idea_version", Integer),
    Column("kind", String(12), nullable=False), Column("status", Text, nullable=False),
    Column("state", JSONB, nullable=False), Column("result", JSONB), created(), updated(),
    ForeignKeyConstraint(["idea_id", "user_id"], ["store.ideas.id", "store.ideas.user_id"]),
    ForeignKeyConstraint(
        ["idea_id", "idea_version"], ["store.idea_versions.idea_id", "store.idea_versions.version"],
    ),
    CheckConstraint("kind IN ('validate', 'discover', 'challenge', 'whatif')"),
    CheckConstraint("idea_version IS NULL OR idea_id IS NOT NULL"),
    Index("ix_runs_user_created", "user_id", "created_at"),
    Index("ix_runs_idea_version", "idea_id", "idea_version"),
)
verdicts = Table(
    "verdicts", metadata, identifier(), Column("idea_id", UUID(as_uuid=False), nullable=False),
    Column("version", Integer, nullable=False), Column("verdict", String(32), nullable=False),
    Column("score", Double), Column("confidence", Double), Column("stability", String(12)),
    Column("payload", JSONB, nullable=False), created(),
    ForeignKeyConstraint(
        ["idea_id", "version"], ["store.idea_versions.idea_id", "store.idea_versions.version"],
    ),
    UniqueConstraint("idea_id", "version"), CheckConstraint("score BETWEEN 0 AND 100"),
    CheckConstraint("confidence BETWEEN 0 AND 1"),
)
dimension_scores = Table(
    "dimension_scores", metadata,
    Column("verdict_id", UUID(as_uuid=False), ForeignKey("store.verdicts.id"), primary_key=True),
    Column("dimension", String(20), primary_key=True), Column("score", Double),
    Column("conf", Double, nullable=False), Column("evidence", JSONB, nullable=False),
    Column("rubric_version", Text, nullable=False), CheckConstraint("score BETWEEN 0 AND 5"),
    CheckConstraint("conf BETWEEN 0 AND 1"),
)
approvals = Table(
    "approvals", metadata, identifier(),
    Column("run_id", UUID(as_uuid=False), ForeignKey("store.runs.id"), nullable=False, index=True),
    Column("action", Text, nullable=False), Column("estimate", JSONB, nullable=False),
    Column("decision", String(12)), Column("decided_at", DateTime(timezone=True)),
    CheckConstraint("decision IN ('approved', 'declined')"),
)
traces_index = Table(
    "traces_index", metadata,
    Column("run_id", UUID(as_uuid=False), ForeignKey("store.runs.id"), primary_key=True),
    Column("cost", Double, nullable=False), Column("latency", Double, nullable=False),
    Column("status", Text, nullable=False),
)
conversations = Table(
    "conversations", metadata,
    Column("idea_id", UUID(as_uuid=False), ForeignKey("store.ideas.id"), primary_key=True),
    Column("turns", JSONB, nullable=False),
)
