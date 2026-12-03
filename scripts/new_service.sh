#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
if [[ ! -x "$root/.venv/bin/python" ]]; then
    printf '%s\n' 'Run make venv before generating a service.' >&2
    exit 1
fi
exec "$root/.venv/bin/python" "$root/scripts/new_service.py" "$@"
