#!/usr/bin/env bash
# preflight.sh [--allow-branch]
# Check that the environment is ready to start a run.
set -euo pipefail

ALLOW_BRANCH=0
while [[ $# -gt 0 ]]; do
    case $1 in
        --allow-branch) ALLOW_BRANCH=1; shift ;;
        -h|--help) printf 'Usage: preflight.sh [--allow-branch]\n'; exit 0 ;;
        *) printf 'Unknown arg: %s\n' "$1" >&2; exit 1 ;;
    esac
done

root_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
fail=0
warn_count=0

ok()   { printf 'OK    %s\n' "$1"; }
fail_() { printf 'FAIL  %s\n' "$1" >&2; fail=1; }
warn() { printf 'WARN  %s\n' "$1"; warn_count=$((warn_count+1)); }

# 1. On main branch (unless --allow-branch)
branch=$(git -C "$root_dir" rev-parse --abbrev-ref HEAD)
if [[ $ALLOW_BRANCH -eq 0 && $branch != main ]]; then
    fail_ "not on main (on '$branch'); pass --allow-branch to skip"
else
    ok "branch: $branch"
fi

# 2. Tree clean (allow AGENTS.md and docs/work-packages/*)
dirty=$(git -C "$root_dir" status --porcelain | \
    grep -v '^ M\|^??' | \
    grep -Ev 'AGENTS\.md|docs/work-packages/' || true)
if [[ -n $dirty ]]; then
    fail_ "tree not clean: $dirty"
else
    ok "tree clean"
fi

# 3. Up to date with origin
git -C "$root_dir" fetch --quiet origin main 2>/dev/null || warn "could not fetch origin"
behind=$(git -C "$root_dir" rev-list --count HEAD..origin/main 2>/dev/null || echo 0)
if [[ $behind -gt 0 ]]; then
    fail_ "local main is $behind commits behind origin/main"
else
    ok "local main up to date"
fi

# 4. Docker
if docker ps >/dev/null 2>&1; then
    ok "docker"
else
    fail_ "docker not working (run: sudo systemctl start docker)"
fi

# 5. minikube profile idea-validator
if minikube status -p idea-validator >/dev/null 2>&1; then
    ok "minikube idea-validator running"
else
    printf 'INFO  minikube idea-validator not running — starting...\n'
    if "$root_dir/scripts/cluster_up.sh" >/dev/null 2>&1; then
        ok "minikube idea-validator started"
    else
        fail_ "could not start minikube idea-validator"
    fi
fi

# 6. kubectl context
if kubectl config use-context idea-validator >/dev/null 2>&1; then
    ok "kubectl context = idea-validator"
else
    fail_ "kubectl context idea-validator not available"
fi

# 7. Ollama
if curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    ok "ollama answers"
else
    fail_ "ollama not responding at :11434"
fi

# 8. Models
for model in qwen2.5:3b qwen2.5:7b; do
    if ollama list 2>/dev/null | grep -q "^${model%:*}:${model#*:}"; then
        ok "ollama model $model"
    else
        # Try with instruct suffix variant
        bare="${model%:*}:${model##*:}-instruct"
        if ollama list 2>/dev/null | grep -q "${model%:*}"; then
            ok "ollama model $model (found as variant)"
        else
            fail_ "ollama model $model not found (run: ollama pull $model)"
        fi
    fi
done

# 9. .env exists
if [[ -f "$root_dir/.env" ]]; then
    ok ".env exists"
else
    fail_ ".env not found — cp .env.example .env and fill in values"
fi

# 10. gh auth
if gh auth status >/dev/null 2>&1; then
    ok "gh auth"
else
    fail_ "gh not authenticated (run: gh auth login)"
fi

# 11. Disk free > 15 GB
avail_kb=$(df -k "$root_dir" | awk 'NR==2{print $4}')
avail_gb=$((avail_kb / 1048576))
if [[ $avail_gb -ge 15 ]]; then
    ok "disk free: ${avail_gb}GB"
else
    fail_ "disk free only ${avail_gb}GB (need 15GB)"
fi

# 12. Optional warnings
GH_PARTNER_USER=$(grep -s 'GH_PARTNER_USER=' "$root_dir/.env" | cut -d= -f2 || true)
[[ -z $GH_PARTNER_USER ]] && warn "GH_PARTNER_USER not set in .env"

JENKINS_URL=$(grep -s 'JENKINS_URL=' "$root_dir/.env" | cut -d= -f2 || true)
[[ -z $JENKINS_URL ]] && warn "JENKINS_URL not set in .env"

printf '\npreflight: %d warn(s)\n' "$warn_count"
if [[ $fail -ne 0 ]]; then
    printf 'preflight: FAILED\n' >&2
    exit 1
fi
printf 'preflight: OK\n'
