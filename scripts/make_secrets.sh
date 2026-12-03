#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
env_file=${1:-"$root/.env"}
if [[ $# -gt 1 || ! -f $env_file ]]; then
    printf '%s\n' 'Usage: scripts/make_secrets.sh [existing .env file]' >&2
    exit 1
fi
"$root/.venv/bin/python" - "$env_file" <<'PY' |
import base64
import json
import sys
from urllib.parse import quote

from dotenv import dotenv_values

settings = dotenv_values(sys.argv[1], interpolate=False)
required = ("POSTGRES_PASSWORD", "JWT_SECRET")
missing = [name for name in required if not settings.get(name)]
if missing:
    sys.exit("Missing .env values: " + ", ".join(missing))
allowed = (*required, "GITHUB_TOKEN", "REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "PRODUCTHUNT_TOKEN",
           "OPENAI_COMPAT_API_KEY")
data = {name: settings[name] for name in allowed if settings.get(name)}
user = settings.get("POSTGRES_USER") or "idea"
password = settings["POSTGRES_PASSWORD"]
data["POSTGRES_USER"] = user
data["DATABASE_URL"] = (
    f"postgresql+psycopg://{quote(user, safe='')}:{quote(password, safe='')}@postgres:5432/idea"
)
print(json.dumps({
    "apiVersion": "v1",
    "kind": "Secret",
    "metadata": {"namespace": "idea-validator", "name": "app-secrets"},
    "type": "Opaque",
    "data": {name: base64.b64encode(value.encode()).decode("ascii") for name, value in data.items()},
}))
PY
    kubectl --context idea-validator apply --server-side -f -
