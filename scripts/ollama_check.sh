#!/usr/bin/env bash
set -euo pipefail

kubectl=(kubectl --context idea-validator -n idea-validator)
pod="ollama-check-$$"
image=curlimages/curl:8.18.0@sha256:d94d07ba9e7d6de898b6d96c1a072f6f8266c687af78a74f380087a0addf5d17

cleanup() {
    "${kubectl[@]}" delete pod "$pod" --ignore-not-found --wait=false >/dev/null
}
trap cleanup EXIT

response=$(timeout 110 "${kubectl[@]}" run "$pod" --image="$image" --restart=Never \
    --attach --quiet --pod-running-timeout=90s --labels='llm-client=true' \
    --overrides='{"spec":{"automountServiceAccountToken":false,"activeDeadlineSeconds":100,"securityContext":{"runAsNonRoot":true,"runAsUser":65534}}}' \
    -- -fsS --max-time 12 http://ollama-host:11434/api/tags)
models=$(jq -er '.models[].name' <<< "$response")
printf '%s\n' "$models"
grep -Fxq 'qwen2.5:3b-instruct' <<< "$models"
grep -Fxq 'qwen2.5:7b-instruct' <<< "$models"
