#!/usr/bin/env bash
# guard_commit.sh [--range <a..b>]
# Inspect staged files (or a commit range) for forbidden content.
set -euo pipefail

RANGE=
while [[ $# -gt 0 ]]; do
    case $1 in
        --range) RANGE=$2; shift 2 ;;
        -h|--help) printf 'Usage: guard_commit.sh [--range <a..b>]\n'; exit 0 ;;
        *) printf 'Unknown arg: %s\n' "$1" >&2; exit 1 ;;
    esac
done

root_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
allowlist="$root_dir/config/large_files_allowlist.txt"

fail=0
errors=()

err() { errors+=("$1"); fail=1; }

# Get list of files to check
if [[ -n $RANGE ]]; then
    mapfile -t files < <(git diff --name-only "$RANGE" 2>/dev/null || true)
else
    mapfile -t files < <(git diff --cached --name-only 2>/dev/null || true)
fi

for f in "${files[@]}"; do
    [[ -e "$root_dir/$f" ]] || continue

    # Forbidden filename patterns
    case "$f" in
        .env|*.pem|*.key|*.gguf) err "FORBIDDEN FILE: $f" ;;
        .venv/*) err "FORBIDDEN PATH (.venv): $f" ;;
        node_modules/*) err "FORBIDDEN PATH (node_modules): $f" ;;
    esac

    # Kubeconfig-like files (contain certificate-authority-data as a YAML key — not in script source)
    # Skip shell scripts and Python scripts to avoid false positives from the grep pattern itself.
    case "$f" in
        *.sh|*.py|*.md) : ;;
        *)
            if [[ -f "$root_dir/$f" ]] && grep -qE '^[^#]*certificate-(authority|client)-data:' "$root_dir/$f" 2>/dev/null; then
                err "POSSIBLE KUBECONFIG: $f"
            fi
            ;;
    esac

    # File size check (> 5 MB)
    size=$(stat -c%s "$root_dir/$f" 2>/dev/null || echo 0)
    if [[ $size -gt 5242880 ]]; then
        allowed=0
        if [[ -f $allowlist ]]; then
            while IFS= read -r pattern; do
                [[ -z $pattern ]] && continue
                # Use glob matching
                # shellcheck disable=SC2254
                case "$f" in
                    $pattern) allowed=1; break ;;
                esac
            done < "$allowlist"
        fi
        [[ $allowed -eq 0 ]] && err "FILE TOO LARGE ($(( size / 1048576 )) MB): $f"
    fi
done

# Secret pattern check on added lines
if [[ -n $RANGE ]]; then
    added_lines=$(git diff "$RANGE" -- . ':(exclude).env.example' 2>/dev/null | grep '^+' | grep -v '^+++' || true)
else
    added_lines=$(git diff --cached -- . ':(exclude).env.example' 2>/dev/null | grep '^+' | grep -v '^+++' || true)
fi

check_pattern() {
    local label=$1 pat=$2
    if echo "$added_lines" | grep -qE "$pat" 2>/dev/null; then
        err "SECRET PATTERN detected ($label)"
    fi
}

check_pattern "GitHub PAT ghp_"       'ghp_[A-Za-z0-9]{20,}'
check_pattern "GitHub PAT github_pat_" 'github_pat_[A-Za-z0-9_]{20,}'
check_pattern "OpenAI key sk-"        'sk-[A-Za-z0-9]{20,}'
check_pattern "AWS AKIA"              'AKIA[0-9A-Z]{16}'
check_pattern "Private key header"   '-----BEGIN [A-Z ]*PRIVATE KEY-----'
check_pattern "JWT_SECRET value"      'JWT_SECRET=[^$"'"'"'][^$"'"'"']{4,}'
check_pattern "PASSWORD value"        'PASSWORD=[^$"'"'"'][^$"'"'"']{4,}'

if [[ $fail -ne 0 ]]; then
    printf '\nguard_commit: BLOCKED\n' >&2
    for e in "${errors[@]}"; do printf '  %s\n' "$e" >&2; done
    exit 1
fi

printf 'guard_commit: OK\n'
