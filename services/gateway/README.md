# M1 — Gateway API

The UI reads its base URL from runtime `config.js`. Sign in with
`POST /auth/login` and send its 60-minute bearer token on profile, run and
idea requests. Registration and login share a 10-per-minute IP limit.
Authenticated endpoints share a 60-per-minute user limit. The gateway allows
five active runs per user and returns `Retry-After` when a limit is reached.

In minikube, the Gateway ingress policy lets the ingress controller and the
project smoke pod reach the service. Uvicorn trusts forwarded addresses on
that private path. For other deployments, set `FORWARDED_ALLOW_IPS` to the
trusted reverse proxy addresses. Connect the UI through the ingress.

`GET /runs/{id}/events` uses the same bearer token and accepts
`Last-Event-ID` for reconnects. `P10_VERIFY_LIMITS=1 scripts/e2e_smoke.sh`
also tests cross-user denial and the live auth limit. This deliberately uses
up the current IP's auth quota for one window.

Set `INPUT_GUARD_ENABLED=true` and a reachable `CRITIC_URL` only when
the Critic implements `POST /guard/input`. When enabled, Gateway blocks
submission if the guard denies it or cannot be reached.
