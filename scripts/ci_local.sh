#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
source scripts/modules.sh
kubectl=(kubectl --context idea-validator -n idea-validator --request-timeout=300s)
commit=$(git rev-parse HEAD)
tag=${commit:0:7}
[[ ${IMAGE_TAG:-$tag} == "$tag" ]] || { echo 'Image tag does not match the checkout.' >&2; exit 1; }

case ${1:-all} in
    all)
        script=$PWD/scripts/ci_local.sh
        export CI_STATE_DIR
        CI_STATE_DIR=$(mktemp -d)
        finish() {
            local status=$?
            if (( status != 0 )); then
                if ! "$script" rollback; then
                    printf 'Rollback failed. Previous images are saved in %s/previous.\n' "$CI_STATE_DIR" >&2
                    exit 1
                fi
                echo 'Pipeline failed, nothing promoted'
            fi
            rm -f -- "$CI_STATE_DIR"/{previous,next}
            rmdir -- "$CI_STATE_DIR"
            exit "$status"
        }
        trap finish EXIT
        for stage in checkout build push deploy smoke; do
            "$script" "$stage"
        done
        ;;
    checkout)
        # Jenkins sets GIT_BRANCH from checkout scm. Local CI uses the current branch.
        branch=${GIT_BRANCH:-$(git branch --show-current)}
        case $branch in main|origin/main|refs/heads/main) ;; *) echo 'CI deploys only main.' >&2; exit 1 ;; esac
        [[ $commit == "$(git rev-parse refs/remotes/origin/main)" ]] || {
            echo 'Checkout must match origin/main. Fetch main and try again.' >&2
            exit 1
        }
        printf 'Checked out main at %s\n' "$tag"
        ;;
    build)
        IMAGE_TAG=$tag scripts/build_images.sh "${modules[@]}"
        ;;
    push)
        : "${CI_STATE_DIR:?}"
        registry=$(timeout 15 docker port idea-validator 5000/tcp | awk '/^127\.0\.0\.1:[0-9]+$/ {print; exit}')
        [[ -n $registry ]] || { echo 'Minikube registry has no host-loopback binding.' >&2; exit 1; }
        temporary="$CI_STATE_DIR/next"
        : > "$temporary"
        for service in "${modules[@]}"; do
            image="$registry/idea/$service:$tag"
            docker tag "idea/$service:$tag" "$image"
            output=$(timeout 180 docker push "$image")
            printf '%s\n' "$output" | tail -n 1
            digest=$(sed -nE 's/^.*digest: (sha256:[0-9a-f]{64}) .*$/\1/p' <<< "$output")
            [[ $digest =~ ^sha256:[0-9a-f]{64}$ ]]
            printf '%s localhost:5000/idea/%s:%s@%s\n' "$service" "$service" "$tag" "$digest" >> "$temporary"
        done
        ;;
    deploy|rollback)
        : "${CI_STATE_DIR:?}"
        previous="$CI_STATE_DIR/previous"
        snapshot() {
            "${kubectl[@]}" get deployment "${modules[@]}" -o json |
                jq -er '.items[] | [.metadata.name, (.spec.template.spec.containers[] | select(.name == "app") | .image)] | @tsv'
        }
        if [[ $1 == deploy ]]; then
            [[ $(wc -l < "$CI_STATE_DIR/next") -eq ${#modules[@]} ]]
            live=$(snapshot)
            [[ $(wc -l <<< "$live") -eq ${#modules[@]} ]]
            printf '%s\n' "$live" > "$previous"
            target="$CI_STATE_DIR/next"
        else
            [[ -s $previous ]] || exit 0
            target=$previous
        fi
        status=0
        while read -r service image; do
            "${kubectl[@]}" set image "deployment/$service" "app=$image" || status=1
        done < "$target"
        for service in "${modules[@]}"; do
            "${kubectl[@]}" rollout status "deployment/$service" --timeout=180s || status=1
        done
        if [[ $1 == rollback && $status == 0 ]]; then
            [[ $(snapshot | sort) == "$(tr ' ' '\t' < "$previous" | sort)" ]]
            echo 'PASS previous deployment images restored'
        fi
        exit "$status"
        ;;
    smoke)
        if [[ ${FORCE_SMOKE_FAIL:-0} == 1 ]]; then
            echo 'FAIL smoke intentionally (FORCE_SMOKE_FAIL=1)' >&2
            exit 1
        fi
        timeout 240 scripts/smoke_test.sh
        ;;
    *) printf 'Usage: %s [all|checkout|build|push|deploy|smoke|rollback]\n' "$0" >&2; exit 2 ;;
esac
