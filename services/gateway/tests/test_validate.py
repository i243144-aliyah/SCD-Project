import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
import pytest_asyncio
import respx
from ideacommon.schemas import RunEvent

from services.gateway.src.main import create_app

USER = UUID(int=1)
OTHER = UUID(int=2)
IDEA = UUID(int=3)
RUN = UUID(int=4)
SECRET = "test-signing-key-with-more-than-32-bytes"
PROFILE = {
    "skills": [], "hours_per_week": 10, "weeks_available": 12,
    "team_size": 2, "compute": "laptop", "goal": "portfolio", "interests": [],
}
STAMP = "2026-12-04T12:00:00Z"
CREDS = {"email": "demo@example.com", "password": "a long test password"}


class MemoryRedis:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.slots: dict[UUID, set[str]] = {}
        self.events: list[tuple[str, dict[str, str]]] = []
        self.heartbeat = False

    async def rate(self, key: str, limit: int, request_id: UUID) -> int:
        self.counts[key] = self.counts.get(key, 0) + 1
        return 45 if self.counts[key] > limit else 0

    async def reserve(self, user_id: UUID, run_id: UUID) -> bool:
        slots = self.slots.setdefault(user_id, set())
        if len(slots) == 5:
            return False
        slots.add(str(run_id))
        return True

    async def active(self, user_id: UUID) -> set[str]:
        return self.slots.get(user_id, set()).copy()

    async def release(self, user_id: UUID, *run_ids: str) -> None:
        self.slots.setdefault(user_id, set()).difference_update(run_ids)

    async def last(self, run_id: UUID) -> tuple[str, dict[str, str]] | None:
        return self.events[-1] if self.events else None

    async def read(self, run_id: UUID, cursor: str) -> list[tuple[str, dict[str, str]]]:
        if self.heartbeat:
            self.heartbeat = False
            return []
        return [event for event in self.events if tuple(map(int, event[0].split("-"))) >
                tuple(map(int, cursor.split("-")))]


@pytest_asyncio.fixture
async def harness(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple[httpx.AsyncClient, MemoryRedis]]:
    monkeypatch.setenv("JWT_SECRET", SECRET)
    monkeypatch.setenv("STORE_URL", "http://store.test")
    monkeypatch.setenv("ORCHESTRATOR_URL", "http://orchestrator.test")
    monkeypatch.setenv("CRITIC_URL", "http://critic.test")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://ui.test")
    monkeypatch.delenv("AGENTOPS_URL", raising=False)
    app = create_app()
    fake = MemoryRedis()
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://gateway.test") as client,
    ):
        app.state.gateway.redis = fake
        yield client, fake


def headers(user: UUID = USER, *, expires: int = 60, secret: str = SECRET) -> dict[str, str]:
    now = datetime.now(UTC)
    token = jwt.encode({"sub": str(user), "iat": now, "exp": now + timedelta(seconds=expires)},
                       secret, algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


def run_data(run_id: UUID = RUN, status: str = "running") -> dict[str, object]:
    return {
        "id": str(run_id), "user_id": str(USER), "idea_id": str(IDEA), "idea_version": 1,
        "kind": "validate", "status": status, "state": {}, "created_at": STAMP, "updated_at": STAMP,
    }


@pytest.mark.asyncio
@respx.mock
async def test_register_and_login(harness: tuple[httpx.AsyncClient, MemoryRedis]) -> None:
    client, _ = harness
    user = {"id": str(USER), "email": CREDS["email"], "created_at": STAMP}
    signup = respx.post("http://store.test/users").respond(201, json=user)
    registered = await client.post("/auth/register", json=CREDS)
    assert registered.status_code == 201
    assert "hash" not in registered.json()
    encoded = json.loads(signup.calls.last.request.content)["hash"]
    assert encoded.startswith("$argon2id$")
    assert CREDS["password"] not in signup.calls.last.request.content.decode()
    login = respx.get("http://store.test/users/by-email").respond(200, json=user | {"hash": encoded})
    result = await client.post("/auth/login", json=CREDS)
    assert result.status_code == 200
    claims = jwt.decode(result.json()["access_token"], SECRET, algorithms=["HS256"])
    assert claims["sub"] == str(USER) and claims["exp"] - claims["iat"] == 3600
    wrong = await client.post("/auth/login", json=CREDS | {"password": "incorrect long password"})
    login.respond(404)
    unknown = await client.post("/auth/login", json=CREDS)
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    signup.respond(409)
    assert (await client.post("/auth/register", json=CREDS)).status_code == 409


@pytest.mark.asyncio
async def test_invalid_tokens_and_credentials(harness: tuple[httpx.AsyncClient, MemoryRedis]) -> None:
    client, _ = harness
    bad: tuple[dict[str, str], ...] = (
        {}, headers(expires=-1), headers(secret=SECRET + "-wrong"),
        {"Authorization": "Bearer not-a-jwt"},
    )
    for auth in bad:
        response = await client.get("/profile", headers=auth)
        assert response.status_code == 401 and response.json()["error"]["code"] == "unauthorized"
    for values in ({"email": "broken"}, {"password": "short"}, {"password": "plaintext\x00secret"}):
        response = await client.post("/auth/register", json=CREDS | values)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"
        assert "plaintext" not in response.text


@pytest.mark.asyncio
@respx.mock
async def test_profile_bounds_and_limits(harness: tuple[httpx.AsyncClient, MemoryRedis]) -> None:
    client, _ = harness
    profile_uri = f"http://store.test/profiles/{USER}"
    respx.put(profile_uri).respond(200, json=PROFILE | {
        "user_id": str(USER), "profile_version": 2, "updated_at": STAMP,
    })
    result = await client.put("/profile", headers=headers(), json=PROFILE | {
        "hours_per_week": 80, "weeks_available": 52, "team_size": 6, "skills": ["skill"] * 20,
    })
    assert result.json()["profile_version"] == 2
    invalid_profiles: tuple[dict[str, object], ...] = (
        {"hours_per_week": 0.9}, {"hours_per_week": 81}, {"weeks_available": 53},
        {"weeks_available": 0}, {"team_size": 0}, {"team_size": 7}, {"skills": ["x"] * 21},
        {"goal": "unknown"}, {"compute": "unknown"}, {"skills": ["one\x7f"]},
    )
    for invalid in invalid_profiles:
        result = await client.put("/profile", headers=headers(), json=PROFILE | invalid)
        assert result.status_code == 422

    lookup = respx.get("http://store.test/users/by-email").respond(404)
    for _ in range(10):
        assert (await client.post("/auth/login", json=CREDS)).status_code == 401
    denied = await client.post("/auth/login", json=CREDS)
    assert denied.status_code == 429 and denied.headers["Retry-After"] == "45"
    assert lookup.call_count == 10

    profile = respx.get(f"http://store.test/profiles/{OTHER}").respond(404)
    for _ in range(60):
        assert (await client.get("/profile", headers=headers(OTHER))).status_code == 404
    assert (await client.get("/profile", headers=headers(OTHER))).status_code == 429
    assert profile.call_count == 60


@pytest.mark.asyncio
@respx.mock
async def test_persist_start_ownership_and_sse(harness: tuple[httpx.AsyncClient, MemoryRedis]) -> None:
    client, fake = harness
    respx.get(f"http://store.test/profiles/{USER}").respond(
        200, json=PROFILE | {"user_id": str(USER), "profile_version": 4, "updated_at": STAMP},
    )
    idea = {"id": str(IDEA), "user_id": str(USER), "title": "Example", "source": "own", "created_at": STAMP}
    respx.post("http://store.test/ideas").respond(201, json=idea)
    respx.get(f"http://store.test/ideas/{IDEA}").respond(200, json=idea)
    respx.post(f"http://store.test/ideas/{IDEA}/versions").respond(201, json={
        "idea_id": str(IDEA), "version": 1, "text": "Demo", "created_at": STAMP,
    })

    def store_run(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["state"]["profile"]["profile_version"] == 4
        return httpx.Response(201, json=run_data(UUID(body["id"])))

    def start(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["idea_id"] == str(IDEA) and body["idea_version"] == 1
        return httpx.Response(202, json={"run_id": body["run_id"], "status": "running"})

    respx.post("http://store.test/runs").mock(side_effect=store_run)
    upstream = respx.post("http://orchestrator.test/runs").mock(side_effect=start)
    result = await client.post(
        "/validate", headers=headers() | {"Origin": "https://ui.test"},
        json={"title": "Example", "idea_text": "Demo"},
    )
    assert result.status_code == 202
    run = UUID(result.json()["run_id"])
    assert result.headers["X-Run-ID"] == str(run)
    assert result.headers["Access-Control-Allow-Origin"] == "https://ui.test"
    assert result.headers["X-Content-Type-Options"] == "nosniff"
    assert upstream.calls.last.request.headers["X-Run-ID"] == str(run)
    respx.get(f"http://store.test/runs/{run}").respond(200, json=run_data(run))
    for path in (
        f"/runs/{run}", f"/runs/{run}/events", f"/ideas/{IDEA}/versions",
        f"/compare?a={IDEA}:1&b={IDEA}:1",
    ):
        denied = await client.get(path, headers=headers(OTHER))
        assert denied.status_code == 404
        assert denied.json()["error"]["code"] == "not_found"
    fake.events = [
        ("1-0", {"event": RunEvent(run_id=str(run), type="run_started").model_dump_json()}),
        ("2-0", {"event": RunEvent(run_id=str(run), type="done").model_dump_json()}),
    ]
    fake.heartbeat = True
    events = await client.get(f"/runs/{run}/events", headers=headers() | {"Last-Event-ID": "1-0"})
    assert events.status_code == 200
    assert ": heartbeat" in events.text and "event: done" in events.text
    assert "run_started" not in events.text
    replay = await client.get(f"/runs/{run}/events", headers=headers() | {"Last-Event-ID": "2-0"})
    assert replay.text == ""
    fake.slots[USER].update(str(uuid4()) for _ in range(4))
    respx.get("http://store.test/runs").respond(200, json=[])
    blocked = await client.post("/validate", headers=headers(), json={"title": "Example", "idea_text": "Demo"})
    assert blocked.status_code == 429 and upstream.call_count == 1


@pytest.mark.asyncio
async def test_oversized_chunked_body(harness: tuple[httpx.AsyncClient, MemoryRedis]) -> None:
    client, _ = harness

    async def chunks() -> AsyncIterator[bytes]:
        yield b"x" * (32 * 1024)
        yield b"x" * (32 * 1024)
        yield b"x"

    result = await client.post("/auth/register", content=chunks())
    assert result.status_code == 413
    assert result.json()["error"]["code"] == "request_too_large"
    assert result.headers["X-Request-ID"]


@pytest.mark.asyncio
@respx.mock
async def test_discover_and_pending_actions(harness: tuple[httpx.AsyncClient, MemoryRedis]) -> None:
    client, _ = harness
    respx.get(f"http://store.test/profiles/{USER}").respond(
        200, json=PROFILE | {"user_id": str(USER), "profile_version": 1, "updated_at": STAMP},
    )

    def stored(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        found = run_data(UUID(payload["id"])) | {"idea_id": None, "idea_version": None, "kind": "discover"}
        assert payload["idea_id"] is None and payload["state"]["niche"] == "education"
        return httpx.Response(201, json=found)

    def started(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload["kind"] == "discover" and payload["niche"] == "education"
        return httpx.Response(202, json={"run_id": payload["run_id"], "status": "running"})

    respx.post("http://store.test/runs").mock(side_effect=stored)
    respx.post("http://orchestrator.test/runs").mock(side_effect=started)
    response = await client.post("/discover", json={"niche": "education"}, headers=headers())
    assert response.status_code == 202
    respx.get(f"http://store.test/ideas/{IDEA}").respond(200, json={
        "id": str(IDEA), "user_id": str(USER), "title": "Test", "source": "own", "created_at": STAMP,
    })
    pending = respx.post(f"http://orchestrator.test/ideas/{IDEA}/challenge").respond(501)
    denied = await client.post(f"/ideas/{IDEA}/challenge", json={"objection": "Test"},
                               headers=headers(OTHER))
    assert denied.status_code == 404 and pending.call_count == 0
    allowed = await client.post(f"/ideas/{IDEA}/challenge", json={"objection": "Test"}, headers=headers())
    assert allowed.status_code == 501 and allowed.json()["error"]["code"] == "not_implemented"
