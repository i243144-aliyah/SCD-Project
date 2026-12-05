# Manual Verification Checklist

This file lists acceptance checks that require human eyes or interactive browser steps.

## R1 — Analyst + AgenticOps

- [ ] `GET /niches` returns a list (even empty) with 200
- [ ] `GET /niches/gaps` returns a list with 200
- [ ] `POST /niches/refresh` completes without 5xx
- [ ] `POST /trace` with a valid TraceRecord list returns 204
- [ ] `GET /runs` returns a list (even empty)
- [ ] `GET /registry` returns `{"entries": {...}}`
- [ ] Minikube cluster is running: `kubectl get pods -n idea-validator`
- [ ] `kubectl top nodes` shows CPU/memory within limits
- [ ] No PVC errors in `kubectl get events -n idea-validator`

## Screenshots to take

1. `kubectl get pods -n idea-validator` — all pods Ready
2. `kubectl top nodes` — resource usage
3. Analyst health endpoint: `curl http://<analyst-svc>/health`
4. Agentops health endpoint: `curl http://<agentops-svc>/health`
