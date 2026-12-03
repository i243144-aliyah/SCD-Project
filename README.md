# Idea Generator with Go / No-Go

## Prerequisites

- Git, GNU Make, curl, and jq
- Python 3.12 with pip and venv
- Node.js 20 or newer and npm
- Docker with Compose and access without sudo
- kubectl and minikube
- Host Ollama with `qwen2.5:3b-instruct` and `qwen2.5:7b-instruct`
- At least 14 GB of system memory

## Quickstart (to be completed)

```sh
make venv
make lint
make type
make test
```

For the local development database and cache, copy `.env.example` to `.env` if
you need to create it. Set `POSTGRES_PASSWORD` and optionally set
`POSTGRES_USER`, which defaults to `idea`.

```sh
docker compose up -d --wait postgres redis
docker compose down
```

The published database and cache ports are available on loopback. Compose retains
the named data volumes on shutdown. Postgres applies `db/init/001_init.sql`
when it initializes an empty volume.

To scaffold a backend, use `scripts/new_service.sh <dir-name> <module-id>`.
Add `[port] --compose` to publish the service on a loopback host port, which
defaults to 8000. The container listens on port 8000. Run
`scripts/build_images.sh [service...]` from the repository to build the service
images. Build logs are written to `/tmp/build-<service>.log`.

<!-- TODO(P00): Document how to start the application once services are available. -->
