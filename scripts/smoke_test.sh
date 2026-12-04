#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
source scripts/modules.sh

kubectl=(kubectl --context idea-validator)
namespace=idea-validator
forward_log=
forward_pid=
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

# Check each backend locally without granting a debug pod broad HTTP access.
for service in "${modules[@]}"; do
    if [[ $service == ui || $service == gateway ]]; then continue; fi
    timeout 15 "${kubectl[@]}" -n "$namespace" exec "deployment/$service" -c app -- \
        python -c 'from urllib.request import urlopen; assert urlopen("http://127.0.0.1:8000/ready", timeout=5).status == 200'
    printf 'PASS %s /ready HTTP 200\n' "$service"
done

forward_log=$(mktemp)
"${kubectl[@]}" -n ingress-nginx port-forward --address 127.0.0.1 \
    service/ingress-nginx-controller :80 > "$forward_log" 2>&1 &
forward_pid=$!
address=
for ((attempt = 0; attempt < 40; attempt++)); do
    address=$(sed -n 's/^Forwarding from \(127\.0\.0\.1:[0-9]*\) -> .*/\1/p' "$forward_log")
    if [[ -n $address ]] || ! kill -0 "$forward_pid" 2>/dev/null; then
        break
    fi
    sleep 0.25
done
if [[ -z $address ]]; then
    cat "$forward_log" >&2
    exit 1
fi

curl -fsS --max-time 10 "http://$address/" | grep '<title>Idea Validator</title>' >/dev/null
curl -fsS --max-time 10 "http://$address/config.js" | grep API_BASE_URL >/dev/null
curl -fsS --max-time 10 "http://$address/api/ready" | jq -e '.status == "ready"' >/dev/null
curl -fsS --max-time 10 "http://$address/api/meta" | jq -e '.service == "gateway"' >/dev/null
curl -fsS --max-time 10 "http://$address/ready" >/dev/null
printf '%s\n' 'PASS ui /ready HTTP 200' 'PASS gateway /ready HTTP 200' \
    'PASS ingress UI and runtime config' 'PASS ingress /api prefix rewrite'
