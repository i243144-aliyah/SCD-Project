#!/usr/bin/env bash
# evidence.sh <run> <name> -- <command...>
set -euo pipefail
usage() { printf 'Usage: scripts/evidence.sh <run> <name> -- <command...>\n' >&2; exit 1; }
[[ $# -ge 4 && $3 == '--' ]] || usage
run=$1; name=$2; shift 3
root_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
outdir="$root_dir/docs/evidence/$run"
mkdir -p "$outdir"
outfile="$outdir/$name.txt"
ts=$(date -u '+%Y-%m-%dT%H:%M:%SZ')
printf '# command: %s\n# timestamp: %s\n# pwd: %s\n\n' "$*" "$ts" "$(pwd)" > "$outfile"
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
set +e
"$@" 2>&1 | tee "$tmp"
rc=${PIPESTATUS[0]}
set -e
total=$(wc -l < "$tmp")
if [[ $total -gt 400 ]]; then
    head -n 200 "$tmp" >> "$outfile"
    printf '\n... %d lines omitted ...\n\n' $((total - 400)) >> "$outfile"
    tail -n 200 "$tmp" >> "$outfile"
else
    cat "$tmp" >> "$outfile"
fi
printf '\n# exit_code: %d\n' "$rc" >> "$outfile"
printf 'Evidence written to %s (exit %d)\n' "$outfile" "$rc" >&2
exit "$rc"
