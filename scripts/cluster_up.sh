#!/usr/bin/env bash
set -euo pipefail

profile=idea-validator
kubectl=(kubectl --context "$profile")

timeout 480 minikube start -p "$profile" --driver=docker --cpus=4 --memory=9216 \
    --cni=calico --insecure-registry="10.0.0.0/8"

for addon in metrics-server ingress registry; do
    timeout 180 minikube -p "$profile" addons enable "$addon"
done

"${kubectl[@]}" wait --for=condition=Ready node --all --timeout=180s
"${kubectl[@]}" wait --for=condition=Ready pod --all -n kube-system \
    --field-selector='status.phase!=Succeeded' --timeout=180s
"${kubectl[@]}" wait --for=condition=Ready pod -A -l k8s-app=calico-node --timeout=180s
"${kubectl[@]}" create namespace "$profile" --dry-run=client -o yaml |
    "${kubectl[@]}" apply -f -
