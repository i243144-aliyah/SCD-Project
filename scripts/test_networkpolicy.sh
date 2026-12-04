#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
kube=(kubectl --context idea-validator -n idea-validator)
scratch=$(mktemp -d /tmp/idea-netpol.XXXXXX)
probe="netpol-probe-$$"
client="$probe-client"
server="$probe-server"
failures=0
cleanup() {
    timeout 30 "${kube[@]}" delete networkpolicy "$probe-ingress" "$probe-egress" \
        --ignore-not-found >/dev/null 2>&1 || true
    timeout 30 "${kube[@]}" delete pod "$client" "$server" \
        --ignore-not-found --timeout=20s >/dev/null 2>&1 || true
    rm -f -- "$scratch"/*
    rmdir -- "$scratch"
}
trap cleanup EXIT

printf '%-6s | %-44s | %s\n' RESULT CHECK EVIDENCE
printf '%s\n' '-------+----------------------------------------------+---------------------------------------------'
check() {
    local label=$1
    shift
    if "$@" >"$scratch/check" 2>&1; then
        printf '%-6s | %-44s | %s\n' PASS "$label" "$(tail -n 1 "$scratch/check")"
    else
        printf '%-6s | %-44s | %s\n' FAIL "$label" "$(tail -n 1 "$scratch/check")"
        sed 's/^/  /' "$scratch/check" >&2
        failures=$((failures + 1))
    fi
}

probe_http() {
    local target=$1 mode=$2 address=$3
    timeout 16 "${kube[@]}" exec "$target" -- python -c '
import json
import socket
import sys
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

mode, address = sys.argv[1:]
# The public policy is IPv4. An unavailable IPv6 fallback can mask an IPv4 timeout.
lookup = socket.getaddrinfo

def ipv4_only(host, port, family=0, type=0, proto=0, flags=0):
    return lookup(host, port, socket.AF_INET, type, proto, flags)

socket.getaddrinfo = ipv4_only
try:
    if mode == "ip-timeout":
        with socket.create_connection((address, 443), timeout=3):
            pass
        raise SystemExit("TCP 443 unexpectedly connected")
    opener = build_opener(ProxyHandler({}))
    with opener.open(address, timeout=3) as response:
        if mode == "ollama":
            models = {item["name"] for item in json.load(response)["models"]}
            assert {"qwen2.5:3b-instruct", "qwen2.5:7b-instruct"} <= models
            print("HTTP 200; both Qwen models listed")
        elif mode == "timeout":
            raise SystemExit(f"Unexpected HTTP {response.status}")
        else:
            assert response.status == 200
            print("HTTP 200")
except (TimeoutError, URLError) as error:
    if mode not in {"timeout", "ip-timeout"} or not isinstance(
        getattr(error, "reason", error), TimeoutError
    ):
        raise
    print("connection timed out as expected")
' "$mode" "$address"
}

tool_fetch() {
    timeout 50 "${kube[@]}" exec deployment/tool-layer -- python -c '
import json
import random
import uuid
from urllib.request import Request, urlopen

# Select an uncached search page while keeping the query broad enough for real results.
for page in random.sample(range(45), 4):
    data = json.dumps({"source": "hn", "operation": "search_by_date", "run_id": str(uuid.uuid4()),
                       "params": {"query": "python", "hits_per_page": 3, "page": page}}).encode()
    request = Request("http://127.0.0.1:8000/fetch", data, {"Content-Type": "application/json"})
    with urlopen(request, timeout=15) as response:
        result = json.load(response)
    if result["items"] and not result["cache_hit"]:
        print("HTTP 200; %d real items; cache_hit=false" % len(result["items"]))
        break
else:
    raise SystemExit("No fresh source items returned")
'
}

labels_present() {
    "${kube[@]}" get pods -l egress-internet=true -o json |
        jq -e '.items | length > 0 and all(.[]; .metadata.labels.app == "tool-layer")' >/dev/null &&
        printf 'only tool-layer has egress-internet=true\n'
}

control_setup() {
    local image
    image=$("${kube[@]}" get deployment tool-layer -o jsonpath='{.spec.template.spec.containers[0].image}') || return
    [[ $image == localhost:5000/idea/tool-layer:* ]] || {
        echo "Tool Layer image is missing the in-node registry prefix"; return 1;
    }
    cat <<YAML | timeout 35 "${kube[@]}" apply -f -
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: ${probe}-ingress
spec:
  podSelector:
    matchLabels: {netpol-test: "${server}"}
  policyTypes: [Ingress]
  ingress:
    - from:
        - podSelector:
            matchLabels: {netpol-test: "${client}"}
      ports: [{protocol: TCP, port: 8000}]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: ${probe}-egress
spec:
  podSelector:
    matchLabels: {netpol-test: "${client}"}
  policyTypes: [Egress]
  egress:
    - to:
        - podSelector:
            matchLabels: {netpol-test: "${server}"}
      ports: [{protocol: TCP, port: 8000}]
---
apiVersion: v1
kind: Pod
metadata:
  name: ${server}
  labels: {netpol-test: "${server}"}
spec:
  automountServiceAccountToken: false
  restartPolicy: Never
  activeDeadlineSeconds: 120
  securityContext: {runAsNonRoot: true, runAsUser: 1000, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: probe
      image: "${image}"
      imagePullPolicy: Always
      command: [python, -m, http.server, "8000"]
      readinessProbe: {tcpSocket: {port: 8000}}
      resources:
        requests: {cpu: 10m, memory: 20Mi}
        limits: {cpu: 100m, memory: 64Mi}
      securityContext: {allowPrivilegeEscalation: false, capabilities: {drop: ["ALL"]}}
---
apiVersion: v1
kind: Pod
metadata:
  name: ${client}
  labels: {netpol-test: "${client}"}
spec:
  automountServiceAccountToken: false
  restartPolicy: Never
  activeDeadlineSeconds: 120
  securityContext: {runAsNonRoot: true, runAsUser: 1000, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: probe
      image: "${image}"
      imagePullPolicy: IfNotPresent
      command: [python, -c, "import time; time.sleep(110)"]
      resources:
        requests: {cpu: 10m, memory: 20Mi}
        limits: {cpu: 100m, memory: 64Mi}
      securityContext: {allowPrivilegeEscalation: false, capabilities: {drop: ["ALL"]}}
YAML
    if [[ ${PIPESTATUS[1]} != 0 ]]; then return 1; fi
    timeout 85 "${kube[@]}" wait --for=condition=Ready "pod/$server" "pod/$client" --timeout=78s || return
    "${kube[@]}" get events --field-selector "involvedObject.name=$server,reason=Pulled" -o json |
        jq -e '.items | length > 0' >/dev/null || { echo "Kubelet did not report a registry pull"; return 1; }
    printf 'kubelet pulled the Tool Layer image with imagePullPolicy=Always\n'
}

control_restriction() {
    local ip address
    ip=$("${kube[@]}" get pod "$server" -o jsonpath='{.status.podIP}') || return
    address="http://$ip:8000/"
    probe_http "$client" allowed "$address" || return
    "${kube[@]}" patch netpol "$probe-ingress" --type merge -p '{"spec":{"ingress":[]}}' >/dev/null || return
    for attempt in 1 2 3 4; do
        if probe_http "$client" timeout "$address" >"$scratch/control" 2>&1; then
            echo 'same client and server: HTTP 200 before restriction, then timeout'
            return
        fi
        sleep 1
    done
    cat "$scratch/control"
    return 1
}

store_init() {
    "${kube[@]}" get pod -l app=store -o json | jq -e '
        [.items[] | select(.metadata.deletionTimestamp == null)
         | select(any(.status.conditions[]?; .type == "Ready" and .status == "True"))
         | select(any(.status.initContainerStatuses[]?;
             .name == "migrate" and .state.terminated.exitCode == 0))]
        | length > 0
    ' >/dev/null && printf 'Store is Ready; migration init exited 0\n'
}

check 'validators HTTPS to example.com' probe_http deployment/validators timeout https://example.com/
check 'validators TCP to 1.1.1.1:443' probe_http deployment/validators ip-timeout 1.1.1.1
check 'tool-layer direct HTTPS to example.com' probe_http deployment/tool-layer allowed https://example.com/
check 'tool-layer POST /fetch' tool_fetch
check 'internet label restricted to tool-layer' labels_present
check 'validators to Ollama (llm-client=true)' probe_http deployment/validators ollama http://ollama-host:11434/api/tags
check 'store to Ollama (no llm-client label)' probe_http deployment/store timeout http://ollama-host:11434/api/tags
check 'registry pull from a policy-selected pod' control_setup
check 'Calico restrictive control' control_restriction
check 'Store migration init and readiness' store_init
check 'service readiness and ingress smoke' timeout 160 scripts/smoke_test.sh
check 'gateway-to-verdict end-to-end smoke' env P10_VERIFY_LIMITS=0 timeout 105 scripts/e2e_smoke.sh

printf '\nFailures: %d\n' "$failures"
(( failures == 0 ))
