#!/usr/bin/env bash
set -euo pipefail
[[ $# == 1 && -f $1 ]] || { echo 'Usage: scripts/restore_snapshot.sh <snapshot.jsonl.gz>' >&2; exit 2; }
gzip -t -- "$1"
kubectl=(kubectl --context idea-validator -n idea-validator)
pod=$("${kubectl[@]}" get cronjob kb-ingestion -o json |
    jq -e '
      .spec.jobTemplate.spec.template |
      .apiVersion="v1" | .kind="Pod" |
      .metadata.generateName="kb-snapshot-restore-" |
      .spec.activeDeadlineSeconds=1800 |
      del(.spec.volumes, .spec.containers[0].volumeMounts) |
      .spec.containers[0].command=["sleep","1800"]
    ' | "${kubectl[@]}" create -f - -o name)
trap 'timeout 45 "${kubectl[@]}" delete "$pod" --ignore-not-found' EXIT
timeout 180 "${kubectl[@]}" wait --for=condition=Ready "$pod"
gzip -dc -- "$1" | timeout 1600 "${kubectl[@]}" exec -i "$pod" -- \
    python -m jobs.ingestion.ingestion restore
