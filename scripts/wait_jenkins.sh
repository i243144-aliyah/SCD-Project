#!/usr/bin/env bash
# wait_jenkins.sh — wait for Jenkins to build the current origin/main HEAD
set -euo pipefail

root_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
env_file="$root_dir/.env"

# Load Jenkins credentials from .env
if [[ ! -f $env_file ]]; then
    printf 'skipped: .env not found\n' >&2; exit 2
fi

JENKINS_URL=$(grep -s '^JENKINS_URL=' "$env_file" | cut -d= -f2 | tr -d '"'"'" || true)
JENKINS_USER=$(grep -s '^JENKINS_USER=' "$env_file" | cut -d= -f2 | tr -d '"'"'" || true)
JENKINS_PASSWORD=$(grep -s '^JENKINS_PASSWORD=' "$env_file" | cut -d= -f2 | tr -d '"'"'" || true)

if [[ -z $JENKINS_URL || -z $JENKINS_USER || -z $JENKINS_PASSWORD ]]; then
    printf 'skipped: JENKINS_URL/USER/PASSWORD not set in .env\n' >&2; exit 2
fi

target_sha=$(git -C "$root_dir" rev-parse origin/main)
short_sha=${target_sha:0:7}
printf 'Waiting for Jenkins build of origin/main %s...\n' "$short_sha"

job=idea-validator
api_url="${JENKINS_URL%/}/job/${job}/api/json?tree=builds[number,result,building,actions[lastBuiltRevision[SHA1]]]{0,20}"
auth="$JENKINS_USER:$JENKINS_PASSWORD"

timeout_s=600  # 10 minutes
interval=20
elapsed=0
found_build=

while [[ $elapsed -lt $timeout_s ]]; do
    response=$(curl -sf -u "$auth" "$api_url" 2>/dev/null || echo '{}')
    # Find build matching our SHA
    while IFS= read -r build_json; do
        build_num=$(echo "$build_json" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('number',''))" 2>/dev/null || true)
        build_result=$(echo "$build_json" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('result') or '')" 2>/dev/null || true)
        building=$(echo "$build_json" | python3 -c "import sys,json; d=json.load(sys.stdin); print(str(d.get('building',False)).lower())" 2>/dev/null || true)
        # Extract SHA from actions
        sha=$(echo "$build_json" | python3 -c "
import sys, json
d = json.load(sys.stdin)
for a in d.get('actions', []):
    r = a.get('lastBuiltRevision', {})
    if r.get('SHA1'):
        print(r['SHA1'])
        break
" 2>/dev/null || true)
        if [[ -n $sha && ${sha:0:${#target_sha}} == "$target_sha" || ${target_sha:0:${#sha}} == "$sha" ]]; then
            found_build=$build_num
            if [[ $building == 'true' ]]; then
                printf '  build #%s: RUNNING...\n' "$build_num"
            elif [[ $build_result == 'SUCCESS' ]]; then
                printf '  build #%s: SUCCESS\n' "$build_num"
                printf 'Jenkins build URL: %s/job/%s/%s/\n' "$JENKINS_URL" "$job" "$build_num"
                exit 0
            elif [[ -n $build_result ]]; then
                printf '  build #%s: %s\n' "$build_num" "$build_result"
                printf 'Jenkins build URL: %s/job/%s/%s/\n' "$JENKINS_URL" "$job" "$build_num"
                exit 1
            fi
        fi
    done < <(echo "$response" | python3 -c "
import sys, json
d = json.load(sys.stdin)
for b in d.get('builds', []):
    print(json.dumps(b))
" 2>/dev/null || true)

    sleep $interval
    elapsed=$((elapsed + interval))
    printf '  waiting... (%ds elapsed)\n' "$elapsed"
done

if [[ -z $found_build ]]; then
    printf 'No Jenkins build found for %s after %ds\n' "$short_sha" "$timeout_s" >&2
    exit 1
fi
printf 'Timed out waiting for Jenkins build of %s\n' "$short_sha" >&2
exit 1
