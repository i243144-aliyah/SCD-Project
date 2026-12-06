#!/usr/bin/env bash
set -euo pipefail

dry_run=false
if [[ ${1:-} == --dry-run ]]; then
    dry_run=true
    shift
fi
if [[ $# -ne 1 || ! -f $1 || $1 != *.gguf ]]; then
    printf '%s\n' 'Usage: scripts/import_model.sh [--dry-run] <path-to-gguf>' >&2
    exit 2
fi

source_path=$(realpath -- "$1")
source_name=$(basename -- "$source_path")
sha=$(sha256sum -- "$source_path" | awk '{print $1}')
destination=/models/scorer.gguf
if $dry_run; then
    printf 'source=%s\nsha256=%s\ndestination=%s\n' "$source_path" "$sha" "$destination"
    exit 0
fi

context=idea-validator
namespace=idea-validator
kubectl --context "$context" -n "$namespace" get pvc models-pvc -o name >/dev/null
image=$(kubectl --context "$context" -n "$namespace" get deployment scorer \
    -o jsonpath='{.spec.template.spec.containers[?(@.name=="app")].image}')
if [[ -z $image || $image == *:unbuilt ]]; then
    printf '%s\n' 'Deploy the scorer image before importing a model.' >&2
    exit 1
fi

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
copy_manifest=$(mktemp)
job_manifest=$(mktemp)
copy_pod=scorer-model-copy
job_name="scorer-model-import-$(date -u +%Y%m%d%H%M%S)"
cleanup() {
    kubectl --context "$context" -n "$namespace" delete pod "$copy_pod" \
        --ignore-not-found >/dev/null 2>&1 || true
    rm -f -- "$copy_manifest" "$job_manifest"
}
trap cleanup EXIT

COPY_POD_IMAGE=$image envsubst '${COPY_POD_IMAGE}' \
    < "$root/k8s/jobs/model-copy-pod.yaml.in" > "$copy_manifest"
kubectl --context "$context" -n "$namespace" apply -f "$copy_manifest"
timeout 180 kubectl --context "$context" -n "$namespace" wait \
    --for=condition=Ready "pod/$copy_pod" --timeout=170s
cat -- "$source_path" |
    timeout 1800 kubectl --context "$context" -n "$namespace" exec -i "$copy_pod" -- \
        python -c 'import shutil, sys; target=open("/models/scorer.gguf", "wb"); shutil.copyfileobj(sys.stdin.buffer, target, 1048576); target.close()'
kubectl --context "$context" -n "$namespace" delete pod "$copy_pod" \
    --wait=true --timeout=60s

JOB_NAME=$job_name \
IMPORT_IMAGE=$image \
MODEL_SHA256=$sha \
MODEL_SOURCE_NAME=$source_name \
envsubst '${JOB_NAME} ${IMPORT_IMAGE} ${MODEL_SHA256} ${MODEL_SOURCE_NAME}' \
    < "$root/k8s/jobs/model-import.yaml.in" > "$job_manifest"
kubectl --context "$context" apply -f "$job_manifest"
timeout 1860 kubectl --context "$context" -n "$namespace" wait \
    --for=condition=complete "job/$job_name" --timeout=1850s
kubectl --context "$context" -n "$namespace" logs "job/$job_name"
kubectl --context "$context" -n "$namespace" create configmap scorer-model-info \
    --from-literal="model_name=$source_name" \
    --from-literal="model_path=$destination" \
    --from-literal="sha256=$sha" \
    --from-literal=verified=true \
    --dry-run=client -o yaml |
    kubectl --context "$context" apply -f -
printf 'Imported and verified %s (%s)\n' "$source_name" "$sha"
