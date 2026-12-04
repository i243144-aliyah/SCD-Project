"""Opt-in integration tests using a temporary database on the dev Postgres instance."""

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from ideacommon.schemas import Dimension
from ideacommon.store import IdeaCreate, IdeaVersionCreate, UserCreate
from pydantic import SecretStr
from redis import Redis
from sqlalchemy import Engine, create_engine, inspect
from sqlalchemy.engine import make_url

from services.store.src.main import create_app
from services.store.src.repositories.database import make_engine, postgres_ready
from services.store.src.repositories.store import StoreRepository
from services.store.src.services.store import Store

pytestmark = pytest.mark.integration
INI = Path(__file__).resolve().parents[1] / "alembic.ini"
TABLES = {
    "users", "profiles", "ideas", "idea_versions", "runs", "verdicts", "dimension_scores",
    "approvals", "traces_index", "conversations", "store_alembic_version",
}
HASH = "$2b$12$" + "a" * 53


@pytest.fixture
def database(monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    raw = os.environ.get("STORE_TEST_DATABASE_URL")
    if not raw:
        pytest.fail("Set STORE_TEST_DATABASE_URL to run Postgres integration tests")
    url = make_url(raw).set(drivername="postgresql+psycopg")
    admin = create_engine(url, isolation_level="AUTOCOMMIT", hide_parameters=True)
    name = "store_test_" + uuid4().hex
    with admin.connect() as connection:
        connection.exec_driver_sql(f'CREATE DATABASE "{name}"')
    address = url.set(database=name).render_as_string(hide_password=False)
    monkeypatch.setenv("DATABASE_URL", address)
    engine = make_engine(SecretStr(address))
    try:
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.exec_driver_sql(f'DROP DATABASE "{name}" WITH (FORCE)')
        admin.dispose()


def test_migrations_up_down(database: Engine) -> None:
    assert not postgres_ready(database)
    config = Config(str(INI))
    command.upgrade(config, "head")
    assert postgres_ready(database)
    assert set(inspect(database).get_table_names(schema="store")) == TABLES
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    assert not postgres_ready(database)
    assert inspect(database).get_table_names(schema="store") == ["store_alembic_version"]
    command.upgrade(config, "head")
    assert postgres_ready(database)


def test_parallel_version_inserts(database: Engine) -> None:
    command.upgrade(Config(str(INI)), "head")
    store = Store(StoreRepository(database))
    user = store.create_user(UserCreate(email="parallel@example.test", hash=SecretStr(HASH)))
    idea = store.create_idea(IdeaCreate(user_id=user.id, source="own", title="Parallel"))
    barrier = Barrier(2)

    def insert_version(number: int) -> int:
        barrier.wait(timeout=10)
        return store.create_version(idea.id, IdeaVersionCreate(text=f"Draft {number}")).version

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(insert_version, (1, 2))) == [1, 2]
    assert [row.version for row in store.versions(idea.id)] == [1, 2]


def test_relational_api(database: Engine) -> None:
    command.upgrade(Config(str(INI)), "head")
    with TestClient(create_app()) as client:
        user = client.post("/users", json={"email": "Api@Example.test", "hash": HASH})
        assert user.status_code == 201
        assert "hash" not in user.json()
        user_id = user.json()["id"]
        assert client.post("/users", json={"email": "api@example.test", "hash": HASH}).status_code == 409
        assert client.get("/users/by-email", params={"email": "API@example.test"}).json()["hash"] == HASH
        idea = client.post("/ideas", json={"title": "Integration", "source": "own", "user_id": user_id})
        assert idea.status_code == 201
        idea_id = idea.json()["id"]
        assert client.get(f"/ideas/{idea_id}").json() == idea.json()
        assert client.get("/ideas", params={"user_id": user_id}).json() == [idea.json()]
        version = client.post(f"/ideas/{idea_id}/versions", json={"text": "Draft"})
        assert version.status_code == 201
        assert client.get(f"/ideas/{idea_id}/versions").json() == [version.json()]
        run = client.post("/runs", json={
            "idea_id": idea_id, "idea_version": 1, "user_id": user_id, "kind": "validate",
        })
        assert run.status_code == 201
        run_id = run.json()["id"]
        assert client.get("/runs", params={"user_id": user_id}).json() == [run.json()]
        assert client.get(f"/runs/{run_id}").json() == run.json()
        assert client.patch(f"/runs/{run_id}", json={"status": "done", "result": {"done": True}}).json()[
            "result"
        ] == {"done": True}
        approval = client.post("/approvals", json={"run_id": run_id, "action": "more tokens"})
        assert approval.status_code == 201
        reply = client.patch(f"/approvals/{approval.json()['id']}", json={"decision": "approved"})
        assert reply.json()["decision"] == "approved"
        assert reply.json()["decided_at"]
        profile = {
            "skills": ["python"], "hours_per_week": 10, "weeks_available": 6, "team_size": 1,
            "compute": "laptop", "goal": "portfolio", "interests": [],
        }
        assert client.put(f"/profiles/{user_id}", json=profile).json()["profile_version"] == 1
        updated = client.put(f"/profiles/{user_id}", json=profile | {"team_size": 2})
        assert updated.json()["profile_version"] == 2
        assert client.get(f"/profiles/{user_id}").json() == updated.json()

        payload = {
            "idea_id": idea_id, "version": 1, "run_id": run_id, "verdict": "GO", "score": 80,
            "confidence": 0.8, "stability": "STABLE", "gates": {}, "thresholds": {},
            "weights": dict(zip(Dimension, (15, 15, 15, 25, 10, 20), strict=True)),
            "scores": [
                {"dimension": dim, "score": 4, "confidence": 0.8,
                 "evidence_ids": ["card_00000000#c0"], "features": {}, "reason": "Fixture",
                 "rubric_version": "r1", "model": "test"}
                for dim in Dimension
            ],
            "versions": {
                "engine_version": "m11@v1", "rubric_set_version": "r1", "profile_version": 2,
                "config_hash": "fixture",
            },
        }
        saved = client.post("/verdicts", json=payload)
        assert saved.status_code == 201
        assert client.get("/verdicts", params={"idea_id": idea_id, "version": 1}).json() == saved.json()
        assert client.post(f"/ideas/{idea_id}/versions", json={"text": "Revision"}).status_code == 201
        payload["scores"][1]["score"] = 3
        assert client.post("/verdicts", json=payload | {"version": 2}).status_code == 201
        params = {"a": f"{idea_id}:1", "b": f"{idea_id}:2"}
        compare = client.get("/compare", params=params)
        assert compare.status_code == 200
        assert [entry["dimension"] for entry in compare.json()["dimensions"]] == list(Dimension)
        assert compare.json()["dimensions"][1] == {"dimension": "competition", "a": 4.0, "b": 3.0}


def test_redis_api(monkeypatch: pytest.MonkeyPatch) -> None:
    address = os.environ.get("STORE_TEST_REDIS_URL")
    if not address:
        pytest.fail("Set STORE_TEST_REDIS_URL to run Redis integration tests")
    monkeypatch.setenv("REDIS_URL", address)
    key = "p09-test-" + uuid4().hex
    with TestClient(create_app()) as client, Redis.from_url(address) as redis:
        for namespace in ("verdict", "retrieval"):
            path = f"/cache/{namespace}/{key}"
            assert client.get(path).json() == {"cache_hit": False, "value": None}
            assert client.put(path, json={"value": {"test": namespace}, "ttl": 20}).status_code == 200
            assert client.get(path).json() == {"cache_hit": True, "value": {"test": namespace}}
            assert 0 < redis.ttl(f"{namespace}:{key}") <= 20
