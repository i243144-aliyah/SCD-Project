#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
source scripts/modules.sh

tag=${1:-}
if [[ $# -ne 1 || ! $tag =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$ || $tag == latest ]]; then
    printf '%s\n' 'Usage: scripts/deploy.sh <tag> (use a versioned image tag)' >&2
    exit 1
fi

context=idea-validator
kubectl=(kubectl --context "$context")
"${kubectl[@]}" -n "$context" get secret app-secrets -o name >/dev/null

build_tag=$(git rev-parse --short HEAD)
if [[ -n $(git --no-optional-locks status --porcelain) ]]; then
    build_tag="$build_tag-dirty"
fi
scripts/build_images.sh "${modules[@]}"

images=()
deployments=()
for module in "${modules[@]}"; do
    image="idea/$module:$tag"
    if [[ $tag != "$build_tag" ]]; then
        docker tag "idea/$module:$build_tag" "$image"
    fi
    images+=("$image")
    deployments+=("deployment/$module")
done

overlay=$(mktemp -d "$(realpath k8s)/.deploy.XXXXXX")
forward_pid=
cleanup() {
    if [[ -n $forward_pid ]]; then
        kill "$forward_pid" 2>/dev/null || true
        wait "$forward_pid" 2>/dev/null || true
    fi
    rm -r -- "$overlay"
}
trap cleanup EXIT

delivery=(--load)
docker_os=$(docker info --format '{{.OperatingSystem}}')
if [[ $docker_os != 'Docker Desktop' ]]; then
    scripts/registry_forward.sh > "$overlay/registry.log" 2>&1 &
    forward_pid=$!
    for ((attempt = 0; attempt < 20; attempt++)); do
        if ! kill -0 "$forward_pid" 2>/dev/null; then
            break
        fi
        if grep -q '^Forwarding from 127.0.0.1:5000' "$overlay/registry.log" &&
           curl -fsS --max-time 2 http://127.0.0.1:5000/v2/ >/dev/null; then
            delivery=()
            break
        fi
        sleep 1
    done
    if (( ${#delivery[@]} )); then
        tail -n 10 "$overlay/registry.log" >&2
        printf '%s\n' 'Registry forward unavailable. Loading images into minikube.' >&2
    fi
else
    printf '%s\n' 'Docker Desktop uses its own loopback; loading images into minikube.'
fi
scripts/push_images.sh "${delivery[@]}" "${images[@]}"

cat > "$overlay/kustomization.yaml" <<'YAML'
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../base
images:
YAML
for module in "${modules[@]}"; do
    printf '  - name: localhost:5000/idea/%s\n    newTag: "%s"\n' "$module" "$tag" \
        >> "$overlay/kustomization.yaml"
done

"${kubectl[@]}" apply -k "$overlay"
scripts/apply_networkpolicy.sh
timeout 330 "${kubectl[@]}" -n "$context" rollout status --timeout=300s "${deployments[@]}"
