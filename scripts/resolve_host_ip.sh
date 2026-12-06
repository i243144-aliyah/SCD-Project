#!/usr/bin/env bash
set -euo pipefail

profile=idea-validator
node_ip=$(timeout 15 minikube -p "$profile" ip || true)
ip=
if [[ -n $node_ip ]]; then
    ip=$(ip -4 route get "$node_ip" 2>/dev/null |
        awk '{for (i=1; i<=NF; i++) if ($i == "src") {print $(i+1); exit}}')
fi
if [[ -z $ip ]]; then
    records=$(timeout 15 minikube -p "$profile" ssh -- getent hosts host.minikube.internal || true)
    ip=$(awk '$1 ~ /^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$/ {print $1; exit}' <<< "$records")
fi
if [[ -z $ip ]]; then
    printf '%s\n' 'Using the Docker bridge gateway for the host address.' >&2
    ip=$(docker inspect "$profile" \
        --format '{{range .NetworkSettings.Networks}}{{println .Gateway}}{{end}}' |
        awk 'NF {print; exit}')
fi
if [[ -z $ip ]]; then
    printf '%s\n' 'Unable to resolve a host IP address for Minikube.' >&2
    exit 1
fi
python3.12 -c 'import ipaddress, sys; print(ipaddress.IPv4Address(sys.argv[1]))' "$ip"
