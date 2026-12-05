#!/usr/bin/env bash
# flow.sh — run automation workflow tool
# Subcommands: start, wp, commit, prbody, status
set -euo pipefail

root_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
flow_dir="$root_dir/.flow"

usage() {
    cat >&2 <<'EOF'
Usage: scripts/flow.sh <subcommand> [args]
  start <run> "<PR title>" <branch>
  wp <WP> "<issue title>" "<labels>" "<milestone>"
  commit "<conventional message>" [--close <WP>]
  prbody
  status
EOF
    exit 1
}

[[ $# -ge 1 ]] || usage
cmd=$1; shift

case $cmd in
start)
    [[ $# -eq 3 ]] || { printf 'Usage: flow.sh start <run> "<title>" <branch>\n' >&2; exit 1; }
    run=$1; title=$2; branch=$3
    # Preflight (allow branch since we may already be on it)
    "$root_dir/scripts/preflight.sh" --allow-branch

    # Switch to main and pull, then create/switch to branch
    current=$(git -C "$root_dir" rev-parse --abbrev-ref HEAD)
    if [[ $current != "$branch" ]]; then
        git -C "$root_dir" switch main
        git -C "$root_dir" pull --ff-only
        git -C "$root_dir" switch -c "$branch" 2>/dev/null || git -C "$root_dir" switch "$branch"
    fi

    mkdir -p "$flow_dir"
    # Create/update run.json
    if [[ ! -f "$flow_dir/run.json" ]]; then
        python3 -c "
import json, sys
d = {'run': sys.argv[1], 'title': sys.argv[2], 'branch': sys.argv[3], 'issues': {}, 'phase': 'started'}
with open(sys.argv[4], 'w') as f: json.dump(d, f, indent=2)
" "$run" "$title" "$branch" "$flow_dir/run.json"
        printf 'Created %s\n' "$flow_dir/run.json"
    else
        printf 'run.json already exists (no-op for existing branch)\n'
    fi
    # Create/update progress.md
    [[ ! -f "$flow_dir/progress.md" ]] && printf '# Run %s Progress\n\n' "$run" > "$flow_dir/progress.md"
    printf 'flow start: on branch %s\n' "$branch"
    ;;

wp)
    [[ $# -eq 4 ]] || { printf 'Usage: flow.sh wp <WP> "<title>" "<labels>" "<milestone>"\n' >&2; exit 1; }
    wp=$1; issue_title=$2; labels=$3; milestone=$4
    wp_file="$root_dir/docs/work-packages/$wp.md"
    [[ -f $wp_file ]] || { printf 'Work package file not found: %s\n' "$wp_file" >&2; exit 1; }

    # Extract first lines of Acceptance section
    acceptance=$(awk '/^\*\*Acceptance/,/^\*\*/' "$wp_file" | head -10 || true)

    # Build issue body
    body="Work package: $wp
File: docs/work-packages/$wp.md

## Acceptance (first lines)
$acceptance"

    # Create GitHub issue
    issue_args=(--title "$issue_title" --body "$body" --assignee @me)
    IFS=',' read -ra label_arr <<< "$labels"
    for l in "${label_arr[@]}"; do
        issue_args+=(--label "$l")
    done
    [[ -n $milestone ]] && issue_args+=(--milestone "$milestone")

    issue_url=$(gh issue create "${issue_args[@]}" 2>/dev/null)
    issue_num=$(echo "$issue_url" | grep -oE '[0-9]+$')
    printf 'Created issue #%s: %s\n' "$issue_num" "$issue_url"

    # Record in run.json
    python3 -c "
import json, sys
with open(sys.argv[1]) as f: d = json.load(f)
d['issues'][sys.argv[2]] = int(sys.argv[3])
with open(sys.argv[1], 'w') as f: json.dump(d, f, indent=2)
" "$flow_dir/run.json" "$wp" "$issue_num"

    printf 'Work package file: %s\n' "$wp_file"
    ;;

commit)
    [[ $# -ge 1 ]] || { printf 'Usage: flow.sh commit "<message>" [--close <WP>]\n' >&2; exit 1; }
    msg=$1; shift
    close_wp=
    while [[ $# -gt 0 ]]; do
        case $1 in
            --close) close_wp=$2; shift 2 ;;
            *) printf 'Unknown arg: %s\n' "$1" >&2; exit 1 ;;
        esac
    done

    # Run guard
    "$root_dir/scripts/guard_commit.sh"

    # Build commit message
    commit_msg="$msg"
    if [[ -n $close_wp && -f "$flow_dir/run.json" ]]; then
        issue_num=$(python3 -c "
import json, sys
with open(sys.argv[1]) as f: d = json.load(f)
print(d.get('issues', {}).get(sys.argv[2], ''))
" "$flow_dir/run.json" "$close_wp")
        [[ -n $issue_num ]] && commit_msg="$commit_msg

Closes #$issue_num"
    fi

    git -C "$root_dir" add -A
    git -C "$root_dir" commit -m "$commit_msg"
    sha=$(git -C "$root_dir" rev-parse --short HEAD)

    # Append to progress.md
    printf '\n- %s %s\n' "$sha" "$msg" >> "$flow_dir/progress.md"
    printf 'Committed %s\n' "$sha"
    ;;

prbody)
    [[ -f "$flow_dir/run.json" ]] || { printf 'No run.json found\n' >&2; exit 1; }
    run_data=$(cat "$flow_dir/run.json")
    run=$(echo "$run_data" | python3 -c "import json,sys; print(json.load(sys.stdin)['run'])")
    title=$(echo "$run_data" | python3 -c "import json,sys; print(json.load(sys.stdin)['title'])")

    # Gather Closes lines
    closes_lines=""
    while IFS='= ' read -r wp num; do
        closes_lines+="Closes #$num  "
    done < <(echo "$run_data" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for wp,num in d.get('issues',{}).items(): print(f'{wp} {num}')
")

    # Build PR body
    report_file="$flow_dir/report-${run}.md"
    report_section=""
    [[ -f $report_file ]] && report_section=$(cat "$report_file")

    pr_labels=$(echo "$run_data" | python3 -c "
import json,sys
d=json.load(sys.stdin)
# Infer labels from run id
run=d['run']
labels={'feat','platform'}
print(','.join(sorted(labels)))
" 2>/dev/null || echo "feat")

    milestone=$(echo "$run_data" | python3 -c "
import json,sys
d=json.load(sys.stdin)
# Try to infer milestone from first WP
issues=d.get('issues',{})
print(list(issues.keys())[0] if issues else '')
" 2>/dev/null || echo "")

    pr_body="$closes_lines

## What
$(echo "$run_data" | python3 -c "import json,sys; print(json.load(sys.stdin).get('title',''))")

## Why
See linked issues and work package files in docs/work-packages/.

## How tested
See evidence in docs/evidence/$run/ and acceptance checks in the report below.

## AI use
Implemented by Claude; reviewed and approved by human.

## Screenshots
See docs/screenshots/ — captions in docs/screenshots/CAPTIONS.md.

---
$report_section"

    printf '%s\n' "$pr_body" > "$flow_dir/pr-body.md"

    python3 -c "
import json, sys
title=sys.argv[1]; labels=sys.argv[2].split(','); milestone=sys.argv[3]
d={'title': title, 'labels': [l for l in labels if l], 'milestone': milestone}
with open(sys.argv[4], 'w') as f: json.dump(d, f, indent=2)
" "$title" "$pr_labels" "$milestone" "$flow_dir/pr.json"

    printf 'PR body written to %s\n' "$flow_dir/pr-body.md"
    printf 'PR json written to %s\n' "$flow_dir/pr.json"
    ;;

status)
    if [[ -f "$flow_dir/run.json" ]]; then
        cat "$flow_dir/run.json"
    else
        printf 'No active run (.flow/run.json not found)\n'
    fi
    printf '\nGit status:\n'
    git -C "$root_dir" status --short
    ;;

*) usage ;;
esac
