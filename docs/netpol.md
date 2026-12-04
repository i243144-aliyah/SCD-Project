# NetworkPolicy

The `idea-validator` namespace denies ingress and egress by default. Kubernetes
DNS is available to every pod on UDP and TCP 53. Ingress-nginx controller pods
may reach `ui:8080` and `gateway:8000`. All other in-namespace connections require
both an egress rule for the caller and an ingress rule for the callee.

## Service allow matrix

| Caller | Allowed namespace targets | Reason |
|---|---|---|
| gateway | store, orchestrator, critic, agentops on TCP 8000 and redis on TCP 6379 | Public API, optional input guard, traces, rate limits and SSE |
| orchestrator | store, verdict, agentops on TCP 8000 and redis on TCP 6379 | Persist runs, evaluate verdicts, trace and publish events |
| scouts | tool-layer on TCP 8000 | Fetch through M5 |
| tool-layer | agentops and kb on TCP 8000 and redis on TCP 6379 | Trace calls, look up existing card sources, and enforce cache, budgets and rate limits |
| store | postgres on TCP 5432 and redis on TCP 6379 | Store repositories, Alembic init container, readiness and cache |
| kb | postgres on TCP 5432 | Knowledge base readiness |
| verdict | agentops on TCP 8000 | Verdict traces |
| agentops | postgres on TCP 5432 | AgentOps readiness |
| analyst, ideation, validators, scorer, critic, ui, postgres, redis | No in-namespace application destinations | Current pods need DNS and their stated exceptions only |

Only `tool-layer` carries `egress-internet=true`. Its public IPv4 rule allows
TCP 443 and excludes RFC 1918, loopback and link-local ranges.

The following pods carry `llm-client=true` for TCP 11434 to the single host
Ollama address. The render script resolves the same IP for the Service endpoint
and NetworkPolicy.

| Workload | Ollama use |
|---|---|
| orchestrator | Agent workflow calls |
| ideation | Ideation and debate |
| validators | Model-backed scoring |
| scorer | Host fallback path when enabled |
| critic | Model-backed checking |

Scouts send source requests through M5. Monitoring ingress remains
`allow-monitoring.yaml.disabled` until P31.

## Apply and verify

On the running `idea-validator` profile and with host Ollama listening on
port 11434, run from the repository root:

```bash
scripts/apply_networkpolicy.sh
kubectl --context idea-validator -n idea-validator rollout restart deployment/store
kubectl --context idea-validator -n idea-validator rollout status deployment/store --timeout=120s
timeout 270 bash -o pipefail -c 'scripts/test_networkpolicy.sh | tee /tmp/p12-networkpolicy.txt'
kubectl --context idea-validator -n idea-validator get netpol
```

The Store restart rechecks migration and readiness under the new policy. The
test starts two temporary control pods. It first allows one directed connection
and then removes that ingress allowance. The same connection must time out. One
control pod uses `imagePullPolicy: Always` to verify the kubelet registry path.
The tests also check loopback readiness within backends and run the ingress
and authenticated end-to-end smoke checks.

For the required screenshot, capture the terminal showing the PASS table rows
for validators timing out to `example.com` and `1.1.1.1`, followed by the
Tool Layer HTTPS and fresh `POST /fetch` passes. Save it as
`docs/screenshots/P12-networkpolicy.png`.
