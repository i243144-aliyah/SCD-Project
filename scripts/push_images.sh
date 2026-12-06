#!/usr/bin/env bash
set -euo pipefail

mode=auto
case ${1:-} in
    --registry) mode=registry; shift ;;
    --load) mode=load; shift ;;
esac
if [[ $# -eq 0 ]]; then
    printf '%s\n' 'Usage: scripts/push_images.sh [--registry|--load] <tagged-image> ...' >&2
    exit 1
fi

for image in "$@"; do
    if [[ ! $image =~ ^idea/[a-z][a-z0-9-]*:[a-zA-Z0-9_][a-zA-Z0-9_.-]*$ ]]; then
        printf 'Expected an image name like idea/service:sha, got %s\n' "$image" >&2
        exit 1
    fi
    target="localhost:5000/$image"
    docker tag "$image" "$target"
    if [[ $mode != load ]]; then
        if timeout 180 docker push "$target"; then
            printf 'Pushed %s to the minikube registry.\n' "$target"
            continue
        elif [[ $mode == registry ]]; then
            exit 1
        fi
        printf 'Registry push failed. Loading %s directly into minikube.\n' "$target" >&2
    fi
    load_timeout=180
    if [[ $image == idea/kb:* || $image == idea/analyst:* ]]; then
        load_timeout=900
    fi
    timeout "$load_timeout" minikube -p idea-validator image load "$target" --overwrite=true
    printf 'Loaded %s. Use imagePullPolicy: IfNotPresent.\n' "$target"
done
