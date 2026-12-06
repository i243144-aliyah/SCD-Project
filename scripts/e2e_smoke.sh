#!/usr/bin/env bash
set -euo pipefail

if [[ $# -gt 1 ]]; then
    printf '%s\n' 'Usage: scripts/e2e_smoke.sh [ingress-base-url]' >&2
    exit 1
fi

base=${1:-}
forward_pid=
forward_log=
cleanup() {
    if [[ -n $forward_pid ]]; then
        kill "$forward_pid" 2>/dev/null || true
        wait "$forward_pid" 2>/dev/null || true
    fi
    if [[ -n $forward_log ]]; then
        rm -f -- "$forward_log"
    fi
}
trap cleanup EXIT

if [[ -z $base ]]; then
    forward_log=$(mktemp)
    kubectl --context idea-validator -n ingress-nginx port-forward --address 127.0.0.1 \
        service/ingress-nginx-controller :80 > "$forward_log" 2>&1 &
    forward_pid=$!
    for ((attempt = 0; attempt < 40; attempt++)); do
        address=$(sed -n 's/^Forwarding from \(127\.0\.0\.1:[0-9]*\) -> .*/\1/p' "$forward_log")
        if [[ -n $address ]]; then
            base="http://$address"
            break
        fi
        if ! kill -0 "$forward_pid" 2>/dev/null; then break; fi
        sleep 0.25
    done
    if [[ -z $base ]]; then
        cat "$forward_log" >&2
        exit 1
    fi
fi

api="${base%/}/api"
credentials() {
    jq -nc --arg email "$1" --arg password "$password" '{email:$email,password:$password}'
}
password="smoke-$(openssl rand -hex 20)"
email="smoke-$(date +%s)-$$@example.com"
account=$(credentials "$email")
curl -fsS --max-time 12 "$api/auth/register" --json "$account" >/dev/null
token=$(curl -fsS --max-time 12 "$api/auth/login" --json "$account" | jq -er .access_token)
auth=("Authorization: Bearer $token")
curl -fsS --max-time 12 -X PUT -H "${auth[0]}" "$api/profile" --json @- <<'JSON' >/dev/null
{
  "skills": ["python"], "hours_per_week": 10, "weeks_available": 12,
  "team_size": 2, "compute": "laptop", "goal": "portfolio", "interests": []
}
JSON
started=$(curl -fsS --max-time 12 -H "${auth[0]}" "$api/validate" --json @- <<'JSON'
{"title":"Portfolio planner","idea_text":"A portfolio planner for students"}
JSON
)
run_id=$(jq -er '.run_id | select(type == "string" and length > 0)' <<< "$started")
printf 'Run %s accepted through ingress\n' "$run_id"

state=
for ((attempt = 0; attempt < 600; attempt++)); do
    state=$(curl -fsS --max-time 5 -H "${auth[0]}" "$api/runs/$run_id")
    status=$(jq -er '.status' <<< "$state")
    if [[ $status == done || $status == error ]]; then break; fi
    sleep 1
done
jq -e --arg run_id "$run_id" '
    .status == "done" and .run_id == $run_id
    and (.verdict | type == "object")
    and .verdict.run_id == $run_id
    and (.verdict.verdict as $label
        | ["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"] | index($label) != null)
    and (.verdict.score == null or (.verdict.score >= 0 and .verdict.score <= 100))
    and ([.verdict.scores[].dimension] | sort ==
        ["competition", "demand_pain", "differentiation", "feasibility", "learning", "risk"])
' <<< "$state" >/dev/null || { printf 'FAIL run status: %s\n' "$state" >&2; exit 1; }

events=$(curl -fsS --no-buffer --max-time 20 -H "${auth[0]}" -H 'Accept: text/event-stream' "$api/runs/$run_id/events")
sed -n 's/^event: /SSE /p' <<< "$events"
grep -Fxq 'event: done' <<< "$events"
sed -n 's/^data: //p' <<< "$events" |
    jq -es --arg run_id "$run_id" '
        map(.type) == ["run_started", "verdict", "done"]
        and all(.[]; .run_id == $run_id)
        and (.[1].data.verdict as $label
            | ["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"] | index($label) != null)
    ' >/dev/null
printf 'PASS verdict %s and SSE done\n' "$(jq -r '.verdict.verdict' <<< "$state")"

if [[ ${P10_VERIFY_LIMITS:-0} == 1 ]]; then
    other=$(credentials "other-$email")
    curl -fsS --max-time 12 "$api/auth/register" --json "$other" >/dev/null
    other_token=$(curl -fsS --max-time 12 "$api/auth/login" --json "$other" | jq -er .access_token)
    for path in "runs/$run_id" "runs/$run_id/events"; do
        status=$(curl -sS --max-time 12 -o /dev/null -w '%{http_code}' \
            -H "Authorization: Bearer $other_token" "$api/$path")
        [[ $status == 403 || $status == 404 ]]
        printf 'PASS cross-user GET /%s denied with HTTP %s
' "$path" "$status"
    done
    for ((attempt = 1; attempt <= 11; attempt++)); do
        headers=$(curl -sS --max-time 12 -D - -o /dev/null "$api/auth/login" --json "$account")
        if [[ $headers == *' 429 '* ]]; then
            grep -qi '^Retry-After: [1-9]' <<< "$headers"
            printf 'PASS repeated /auth/login returned HTTP 429 with Retry-After
'
            exit 0
        fi
    done
    echo 'FAIL expected HTTP 429' >&2
    exit 1
fi
