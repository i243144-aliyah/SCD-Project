#!/bin/sh
set -eu

mkdir -p /tmp/idea-ui
# Encode arbitrary URL bytes without interpolating them into JavaScript source.
encoded_url=$(printf '%s' "${API_BASE_URL:-}" | base64 | tr -d '\n')
printf 'window.__CONFIG__ = { API_BASE_URL: new TextDecoder().decode(Uint8Array.from(atob("%s"), char => char.charCodeAt(0))) };\n' \
    "$encoded_url" > /tmp/idea-ui/config.js
version=${GIT_SHA:-unknown}
case "$version" in
    *[!a-zA-Z0-9._-]*) version=unknown ;;
esac
printf '{"service":"ui","module_id":"M1","version":"%s"}\n' "$version" > /tmp/idea-ui/meta.json
