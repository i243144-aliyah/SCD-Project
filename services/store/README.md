# M2 — Store

Store owns application data in PostgreSQL's `store` schema and keeps expiring verdict
and retrieval values in Redis. Clients reach this service over the internal HTTP API.
The Gateway hashes passwords before creating users. Only `GET /users/by-email`
returns the hash, for the Gateway's authentication flow.

## Migrations and tests

Run `docker compose up -d postgres redis`, set `DATABASE_URL` for the dev database,
then run `make store-migrate` from the repository root. Kubernetes runs
`alembic upgrade head` in the Store pod's `migrate` init container. Readiness requires
the expected Alembic revision and a reachable Redis instance.

```bash
.venv/bin/pytest services/store -q
# Set these connection strings in the environment before running integration tests.
# The Postgres account must be allowed to create a temporary database.
.venv/bin/pytest services/store -q -m integration
```

Integration tests read `STORE_TEST_DATABASE_URL` and `STORE_TEST_REDIS_URL`.

## Internal API conventions

- Create models use server-generated UUIDs. `POST /runs` also accepts a caller-provided
  UUID. List endpoints accept a `user_id` filter. `PATCH /runs/{run_id}` updates only supplied fields.
- `POST /verdicts` accepts the shared `Verdict` object. Store keeps the current verdict for
  each idea version and updates its dimension rows in the same transaction.
- `GET /compare?a=<idea_id>:<version>&b=<idea_id>:<version>` aligns all six dimensions.
- Cache writes accept `{"value": ..., "ttl": ...}`. Cache reads return
  `{"cache_hit": ..., "value": ...}`. TTLs are seconds. Defaults are set with
  `STORE_VERDICT_TTL` and `STORE_RETRIEVAL_TTL`. Callers can use
  `ideacommon.cache_keys` to build consistent keys.
