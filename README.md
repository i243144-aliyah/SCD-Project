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

## Local Kubernetes foundation

Run `make venv` and set `POSTGRES_PASSWORD` and `JWT_SECRET` in the ignored
`.env` file. The project uses the `idea-validator` minikube profile and
namespace. Start Ollama on the host with `OLLAMA_HOST=0.0.0.0` and both required
models installed. The renderer uses the IPv4 address returned by
`getent hosts host.minikube.internal` inside the node, with the Docker bridge
gateway as fallback. Set `OLLAMA_HOST_IP` for rendering if the host needs a
different reachable IPv4 address.

```sh
scripts/cluster_up.sh
scripts/make_secrets.sh
kubectl --context idea-validator apply -f "$(scripts/render_ollama_host.sh)"
```

Follow the [walking skeleton runbook](docs/runbook.md) to deploy the tagged
images along with Postgres and Redis. After deployment, run
`scripts/ollama_check.sh` to verify the host Ollama route.

Run `scripts/registry_forward.sh` in a separate terminal while pushing.
`scripts/build_images.sh --push [service...]` builds and delivers images.
Use `localhost:5000/idea/<service>:<tag>` with `imagePullPolicy: IfNotPresent`
in pod specs. Include the `-dirty` suffix when the build reports it.
To deliver an image already built, run `scripts/push_images.sh idea/<service>:<tag>`.
The script falls back to loading the same registry-qualified image name into
minikube when the push fails. Use `--load` to select that path explicitly.
Stop the port forward with Ctrl+C when the upload finishes.

<!-- TODO(P00): Document how to start the application once services are available. -->
