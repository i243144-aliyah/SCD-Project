#!/usr/bin/env bash
set -euo pipefail

exec kubectl --context idea-validator -n kube-system port-forward \
    --address 127.0.0.1 service/registry 5000:80
