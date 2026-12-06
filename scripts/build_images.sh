#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
sha=$(git rev-parse --short HEAD)
tag=$sha
if [[ -n $(git --no-optional-locks status --porcelain) ]]; then
    tag="$sha-dirty"
fi

if [[ -n ${IMAGE_TAG:-} ]]; then
    [[ $IMAGE_TAG =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}$ ]] || exit 2
    tag=$IMAGE_TAG
    sha=$IMAGE_TAG
fi

push=false
if [[ ${1:-} == --push ]]; then
    push=true
    shift
fi
services=("$@")
if (( ${#services[@]} == 0 )); then
    for dockerfile in services/*/Dockerfile; do
        service=${dockerfile#services/}
        services+=("${service%/Dockerfile}")
    done
fi

for service in "${services[@]}"; do
    if [[ ! $service =~ ^[a-z]([a-z0-9-]{0,61}[a-z0-9])?$ || ! -f services/$service/Dockerfile ]]; then
        printf 'No service Dockerfile for %s\n' "$service" >&2
        exit 1
    fi
done
if (( ${#services[@]} == 0 )); then
    printf '%s\n' 'No service Dockerfiles found.'
    exit 0
fi

pip_args=()
for variable in PIP_INDEX_URL PIP_TRUSTED_HOST; do
    if [[ -n ${!variable:-} ]]; then
        pip_args+=(--build-arg "$variable")
    fi
done

for service in "${services[@]}"; do
    image="idea/$service:$tag"
    log="/tmp/build-$service.log"
    temporary=$(mktemp "/tmp/build-$service.XXXXXX")
    status=0
    build_timeout=600
    if [[ $service == kb || $service == analyst ]]; then
        build_timeout=1800
    fi
    timeout "$build_timeout" docker build --build-arg "GIT_SHA=$sha" "${pip_args[@]}" \
        -t "$image" -f "services/$service/Dockerfile" . > "$temporary" 2>&1 || status=$?
    mv -fT -- "$temporary" "$log"
    tail -n 10 -- "$log"
    if (( status != 0 )); then
        printf 'Build failed for %s (log %s)\n' "$image" "$log" >&2
        exit "$status"
    fi
    printf 'Built %s (log %s)\n' "$image" "$log"
    if "$push"; then
        scripts/push_images.sh "$image"
    fi
done
