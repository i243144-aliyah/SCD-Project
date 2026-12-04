#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
kube=(kubectl --context idea-validator -n idea-validator)
rendered=$(timeout 35 scripts/render_ollama_host.sh)
timeout 40 "${kube[@]}" apply -k k8s/base/netpol
timeout 40 "${kube[@]}" apply -f "$rendered"

# Applying an updated Kustomization does not prune policies removed from its source.
timeout 40 "${kube[@]}" delete netpol allow-service-and-dns-egress default-deny-egress \
    --ignore-not-found

# Existing clusters need only a template label patch, without resetting their running image tags.
patches=$(kubectl kustomize k8s/base | .venv/bin/python -c '
import json
import sys
import yaml

for obj in yaml.safe_load_all(sys.stdin):
    if obj["kind"] != "Deployment":
        continue
    template = obj["spec"]["template"]
    labels = template.get("metadata", {}).get("labels", {})
    opt_ins = {key: labels[key] for key in ("egress-internet", "llm-client") if key in labels}
    if opt_ins:
        print(obj["metadata"]["name"], json.dumps({"spec": {"template": {"metadata": {"labels": opt_ins}}}}))
')
deployments=()
while read -r service patch; do
    timeout 20 "${kube[@]}" patch "deployment/$service" --type merge -p "$patch"
    deployments+=("deployment/$service")
done <<< "$patches"
timeout 160 "${kube[@]}" rollout status --timeout=150s "${deployments[@]}"
