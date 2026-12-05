#!/usr/bin/env bash
# ship.sh [--wait]
# Push the current branch, open a PR (if not yet), enable auto-merge.
# Human-only tool: runs AFTER Codex prints READY TO SHIP.
set -euo pipefail

WAIT=0
while [[ $# -gt 0 ]]; do
    case $1 in
        --wait) WAIT=1; shift ;;
        -h|--help) printf 'Usage: scripts/ship.sh [--wait]\n'; exit 0 ;;
        *) printf 'Unknown arg: %s\n' "$1" >&2; exit 1 ;;
    esac
done

root_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
branch=$(git -C "$root_dir" rev-parse --abbrev-ref HEAD)

# Safety checks
if [[ $branch == main ]]; then
    printf 'ERROR: refusing to ship from main\n' >&2; exit 1
fi
if [[ -n $(git -C "$root_dir" status --porcelain) ]]; then
    printf 'ERROR: tree is dirty; commit or stash changes first\n' >&2; exit 1
fi

# Secret guard on the range to push
"$root_dir/scripts/guard_commit.sh" --range "origin/main..HEAD"

# Push
printf 'Pushing %s...\n' "$branch"
git -C "$root_dir" push -u origin HEAD

# Open PR if none exists
pr_number=$(gh pr view --repo "$(gh repo view --json nameWithOwner -q .nameWithOwner)" \
    --head "$branch" --json number -q .number 2>/dev/null || true)

if [[ -z $pr_number ]]; then
    flow_json="$root_dir/.flow/pr.json"
    if [[ -f $flow_json ]]; then
        title=$(python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('title',''))" < "$flow_json")
        labels=$(python3 -c "import json,sys; d=json.load(sys.stdin); print(','.join(d.get('labels',[])))" < "$flow_json")
        milestone=$(python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('milestone',''))" < "$flow_json")
    else
        title="$branch"
        labels=""
        milestone=""
    fi

    body_file="$root_dir/.flow/pr-body.md"
    [[ ! -f $body_file ]] && body_file="/dev/null"

    GH_PARTNER_USER=$(grep -s '^GH_PARTNER_USER=' "$root_dir/.env" | cut -d= -f2 | tr -d '"'"'" || true)

    pr_args=(--base main --head "$branch" --title "$title" --body-file "$body_file" --assignee @me)
    [[ -n $labels ]] && pr_args+=(--label "$labels")
    [[ -n $milestone ]] && pr_args+=(--milestone "$milestone")
    [[ -n $GH_PARTNER_USER ]] && pr_args+=(--reviewer "$GH_PARTNER_USER")

    pr_url=$(gh pr create "${pr_args[@]}")
    pr_number=$(echo "$pr_url" | grep -oE '[0-9]+$')
    printf 'PR created: %s\n' "$pr_url"
else
    pr_url="https://github.com/$(gh repo view --json nameWithOwner -q .nameWithOwner)/pull/$pr_number"
    printf 'PR already exists: %s\n' "$pr_url"
fi

# Enable auto-merge
gh pr merge "$pr_number" --auto --rebase 2>/dev/null || true
printf 'Auto-merge enabled for PR #%s\n' "$pr_number"

if [[ $WAIT -eq 0 ]]; then
    exit 0
fi

# Poll until merged, closed, or checks fail
printf 'Waiting for PR #%s to merge...\n' "$pr_number"
timeout_s=21600  # 6 hours
interval=30
elapsed=0

while [[ $elapsed -lt $timeout_s ]]; do
    state=$(gh pr view "$pr_number" --json state,mergeStateStatus,reviewDecision \
        -q '"\(.state) merge=\(.mergeStateStatus) review=\(.reviewDecision)"' 2>/dev/null || echo "OPEN merge=UNKNOWN review=NONE")
    printf '  [%s] %s\n' "$(date -u '+%H:%M:%S')" "$state"

    if echo "$state" | grep -q '^MERGED'; then
        printf 'PR #%s merged!\n' "$pr_number"
        git -C "$root_dir" switch main
        git -C "$root_dir" pull --ff-only
        "$root_dir/scripts/wait_jenkins.sh" || exit 1
        exit 0
    fi
    if echo "$state" | grep -q '^CLOSED'; then
        printf 'PR #%s was closed\n' "$pr_number" >&2; exit 1
    fi
    if echo "$state" | grep -q 'merge=BLOCKED'; then
        # Check if it is a CI failure
        failing=$(gh pr checks "$pr_number" 2>/dev/null | grep FAIL || true)
        if [[ -n $failing ]]; then
            printf 'CI FAILED: paste the FIX CI prompt into Codex\n' >&2
            printf '%s\n' "$failing" >&2
            exit 1
        fi
    fi

    sleep $interval
    elapsed=$((elapsed + interval))
done

printf 'Timed out waiting for PR #%s\n' "$pr_number" >&2
exit 1
