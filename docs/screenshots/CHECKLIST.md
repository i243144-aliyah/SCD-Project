# Submission screenshot checklist

The project statement requires the screenshots below. Existing images are prior
evidence; they do not prove the current uncommitted branch is accepted. `STILL-MANUAL`
items need a fresh screenshot after the relevant workflow or feature is available.

| Requirement | Status | Existing file or exact action |
|---|---|---|
| Protected `main` and pull request with required checks | MANUAL-DONE-EARLIER | [P06-branch-protection.png](./P06-branch-protection.png), [P06-pr-required-checks.png](./P06-pr-required-checks.png) |
| Merge-conflict pull request | MANUAL-DONE-EARLIER | [P06-conflict-pr.png](./P06-conflict-pr.png), [P06-conflict-resolved.png](./P06-conflict-resolved.png) |
| Green and failing GitHub Actions | MANUAL-DONE-EARLIER | [P06-actions-green.png](./P06-actions-green.png), [P06-actions-failing.png](./P06-actions-failing.png) |
| Green and failing Jenkins runs | MANUAL-DONE-EARLIER | [P07-jenkins-green.png](./P07-jenkins-green.png), [P07-jenkins-failing.png](./P07-jenkins-failing.png) |
| All Kubernetes pods running | STILL-MANUAL | After final deployment, run `kubectl --context idea-validator -n idea-validator get pods -o wide`; save the complete terminal output as `docs/screenshots/all-pods.png`. |
| Rollout and rollback | STILL-MANUAL | Implement/run the P32 rollout demo; capture successful `kubectl rollout status`, deliberate failed rollout, `kubectl rollout undo`, and post-rollback smoke result as `rollout.png` and `rollback.png`. |
| NetworkPolicy test | MANUAL-DONE-EARLIER | [P12-networkpolicy.png](./P12-networkpolicy.png) |
| Interface: profile | STILL-MANUAL | Open the local UI at `http://127.0.0.1:8080/` after port-forwarding ingress; capture saved profile view as `ui-profile.png`. |
| Interface: Discover results | STILL-MANUAL | Use the UI to complete Discover and capture the ranked result cards as `ui-discover.png`. |
| Interface: verdict card | MANUAL-DONE-EARLIER | [P05-ui-verdict.png](./P05-ui-verdict.png); recapture if the final UI differs. |
| Interface: Challenge | STILL-MANUAL | Complete a challenge in the UI and capture the accepted/rejected objection outcome as `ui-challenge.png`. |
| Interface: what-if version 2 | STILL-MANUAL | Apply a proposed change, confirm re-scoring/version 2, and capture as `ui-what-if-v2.png`. |
| Interface: INSUFFICIENT EVIDENCE | STILL-MANUAL | Submit a thin-evidence idea and capture the abstention explanation as `ui-insufficient-evidence.png`. |
| Agent trace | STILL-MANUAL | Run a successful validation, open the corresponding trace by run ID, and capture as `trace.png`. |
| Observability dashboard | STILL-MANUAL | Complete P31 monitoring; open the local Grafana dashboard and capture as `dashboard.png`. |
| Drift report | STILL-MANUAL | Generate the P31 report for the current date and capture the report/result as `drift-report.png`. |
| Retrieval result | STILL-MANUAL | Complete the 20-query retrieval evaluation; capture representative ranked evidence and query as `retrieval-result.png`. |
| Fine-tuning comparison | STILL-MANUAL | Run the base/fine-tuned/large model comparison and capture measured results as `finetuning-comparison.png`. |

Do not mark an item done from a code path or an old test alone; retain the
corresponding real output and caption each screenshot in `CAPTIONS.md`.
