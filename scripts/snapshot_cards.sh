#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

output=${1:-data/snapshots/cards-$(TZ=Asia/Karachi date +%F).jsonl.gz}
mkdir -p -- "$(dirname -- "$output")"
temporary=$(mktemp "${output}.XXXXXX")
trap 'rm -f -- "$temporary"' EXIT
timeout 180 kubectl --context idea-validator -n idea-validator exec deployment/kb -- \
    python -m jobs.ingestion.ingestion export | gzip -n > "$temporary"
size=$(wc -c < "$temporary")
if (( size > 25000000 )); then
    mv -- "$temporary" "${output}.oversize"
    printf 'Snapshot is %s bytes. Ask how to share %s before committing.\n' \
        "$size" "${output}.oversize" >&2
    exit 1
fi
mv -- "$temporary" "$output"
printf '%s %s bytes\n' "$output" "$size"
