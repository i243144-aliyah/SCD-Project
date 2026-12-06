# Walking skeleton runbook

## Deploy and verify

Bring up the minikube foundation and load the local Secret using the
[repository setup instructions](../README.md). From the repository root, run:

```sh
scripts/deploy.sh "$(git rev-parse --short HEAD)-p04"
scripts/smoke_test.sh
kubectl --context idea-validator -n idea-validator get pods
kubectl --context idea-validator -n idea-validator top pods
```

Choose a fresh tag when the image contents change. The deploy script builds
all 14 images, forwards the minikube registry while pushing, and falls back to
minikube image loading when needed. It applies a temporary Kustomize overlay
with the requested tag and waits for all Deployments. Build logs are in
`/tmp/build-<service>.log`.

## Logs and browser access

```sh
kubectl --context idea-validator -n idea-validator logs deployment/gateway
kubectl --context idea-validator -n ingress-nginx port-forward service/ingress-nginx-controller 8080:80
```

Open `http://127.0.0.1:8080/` and look for **Gateway ready**. The UI reads its
API address from `/config.js` at runtime. Ingress routes `/api/ready` to the
gateway's `/ready`. Stop the port forward with Ctrl+C when finished.

## Thin-slice validation

After deploying the thin slice, `scripts/e2e_smoke.sh` starts a validation
through ingress and checks the final verdict and streamed completion. For the
browser check, use the same port forward above, enter an idea, and press
**Validate**. The event list shows `run_started`, `verdict`, and `done`.
The verdict is calculated from the live evidence and scorer output, so its
label and score can vary. To correlate a smoke run with
its service traces, filter `kubectl --context idea-validator -n idea-validator
logs deployment/agentops` by the run ID printed by the script.

When the CPU GGUF scorer is active, dimension requests queue behind its single
inference worker, so a full validation can take several minutes. Wait for a
terminal run status before checking the verdict or SSE stream; scoring or
verdict-service failures are reported as `error`, not a successful empty result.
