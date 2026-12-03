#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
source scripts/modules.sh

kubectl=(kubectl --context idea-validator)
namespace=idea-validator
pod="smoke-$$"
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
    "${kubectl[@]}" -n "$namespace" delete pod "$pod" --ignore-not-found --timeout=20s >/dev/null
}
trap cleanup EXIT

timeout 30 "${kubectl[@]}" -n "$namespace" run "$pod" \
    --image=curlimages/curl:8.18.0@sha256:d94d07ba9e7d6de898b6d96c1a072f6f8266c687af78a74f380087a0addf5d17 \
    --labels=app=smoke --restart=Never \
    --overrides='{"spec":{"automountServiceAccountToken":false,"activeDeadlineSeconds":120,"securityContext":{"runAsNonRoot":true,"runAsUser":65534}}}' \
    --command -- sh -ec '
        for service do
            port=8000
            if [ "$service" = ui ]; then port=8080; fi
            status=$(curl -sS -o /dev/null -w "%{http_code}" --max-time 6 \
                "http://$service:$port/ready")
            if [ "$status" != 200 ]; then
                printf "FAIL %s /ready HTTP %s\n" "$service" "$status" >&2
                exit 1
            fi
            printf "PASS %s /ready HTTP %s\n" "$service" "$status"
        done
    ' sh "${modules[@]}" >/dev/null

# Read completed container logs so fast checks at startup are included.
exit_code='{.status.containerStatuses[0].state.terminated.exitCode}'
"${kubectl[@]}" -n "$namespace" wait "pod/$pod" \
    --for="jsonpath=$exit_code" --timeout=125s >/dev/null
"${kubectl[@]}" -n "$namespace" logs "$pod"
[[ $("${kubectl[@]}" -n "$namespace" get pod "$pod" -o "jsonpath=$exit_code") == 0 ]]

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
printf '%s\n' 'PASS ingress UI and runtime config' 'PASS ingress /api prefix rewrite'
