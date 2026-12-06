#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 || ! $1 =~ ^(finetuned|ollama_base|ollama_large)$ ]]; then
    printf '%s\n' 'Usage: scripts/set_scorer_backend.sh <finetuned|ollama_base|ollama_large>' >&2
    exit 2
fi

backend=$1
kubectl --context idea-validator -n idea-validator create configmap scorer-config \
    --from-literal="SCORER_BACKEND=$backend" \
    --from-literal=SCORER_MODEL_PATH=/models/scorer.gguf \
    --dry-run=client -o yaml |
    kubectl --context idea-validator apply -f -
kubectl --context idea-validator -n idea-validator rollout restart deployment/scorer
timeout 360 kubectl --context idea-validator -n idea-validator \
    rollout status deployment/scorer --timeout=350s
kubectl --context idea-validator -n idea-validator exec deployment/scorer -- \
    python -c 'import json, urllib.request; print(json.dumps(json.load(urllib.request.urlopen("http://127.0.0.1:8000/ready", timeout=5))))'
