#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
umask 077
mkdir -p jenkins/.runtime
temporary=$(mktemp jenkins/.runtime/kubeconfig.XXXXXX)
trap 'rm -f -- "$temporary"' EXIT

profile=idea-validator
ip=$(timeout 15 docker inspect --format '{{with index .NetworkSettings.Networks "idea-validator"}}{{.IPAddress}}{{end}}' "$profile")
[[ -n $ip ]] || { echo 'The minikube node is missing from the idea-validator network.' >&2; exit 1; }
timeout 15 kubectl --context "$profile" config view --minify --flatten --raw > "$temporary"
cluster=$(kubectl --kubeconfig "$temporary" config view -o jsonpath='{.contexts[0].context.cluster}')
kubectl --kubeconfig "$temporary" config set-cluster "$cluster" --server="https://$ip:8443" >/dev/null
mv -fT -- "$temporary" jenkins/.runtime/kubeconfig
echo 'Wrote the self-contained kubeconfig to jenkins/.runtime/kubeconfig.'
