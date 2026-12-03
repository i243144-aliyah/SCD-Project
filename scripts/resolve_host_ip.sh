#!/usr/bin/env bash
set -euo pipefail

profile=idea-validator
records=$(timeout 15 minikube -p "$profile" ssh -- getent hosts host.minikube.internal || true)
ip=$(awk '$1 ~ /^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$/ {print $1; exit}' <<< "$records")
if [[ -z $ip ]]; then
    printf '%s\n' 'Using the Docker bridge gateway for the host address.' >&2
    ip=$(docker inspect "$profile" \
        --format '{{range .NetworkSettings.Networks}}{{println .Gateway}}{{end}}' |
        awk 'NF {print; exit}')
fi
python3.12 -c 'import ipaddress, sys; print(ipaddress.IPv4Address(sys.argv[1]))' "$ip"
