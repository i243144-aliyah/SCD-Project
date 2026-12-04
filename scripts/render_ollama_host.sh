#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
if [[ -z ${OLLAMA_HOST_IP:-} ]]; then
    OLLAMA_HOST_IP=$("$root/scripts/resolve_host_ip.sh")
fi
OLLAMA_HOST_IP=$(python3.12 -c 'import ipaddress, sys; print(ipaddress.IPv4Address(sys.argv[1]))' \
    "$OLLAMA_HOST_IP")
export OLLAMA_HOST_IP

base="$root/k8s/base"
temporary=$(mktemp "$base/.ollama-host.XXXXXX")
trap 'rm -f -- "$temporary"' EXIT
{
    cat "$base/ollama-host.yaml"
    printf '%s\n' '---'
    cat "$base/netpol/allow-ollama-egress.yaml.in"
} | envsubst '${OLLAMA_HOST_IP}' > "$temporary"
target="$base/ollama-host.generated.yaml"
mv -- "$temporary" "$target"
printf '%s\n' "$target"
