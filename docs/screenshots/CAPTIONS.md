# P05 and P06 evidence

P05-ui-verdict.png — The live P05 UI displayed run_started, verdict, done, and the fixed GO verdict of 70.5.

P06-branch-protection.png — The active main ruleset requires an approval and status checks. [Ruleset](https://github.com/i243144-aliyah/SCD-Project/rules/28664078)

P06-pr-required-checks.png — The merged P06 PR records the partner approval. [PR #7](https://github.com/i243144-aliyah/SCD-Project/pull/7)

P06-actions-failing.png — The throwaway PR's deliberately failing unit-tests job. [Actions run](https://github.com/i243144-aliyah/SCD-Project/actions/runs/47283739917) · [PR #16](https://github.com/i243144-aliyah/SCD-Project/pull/16)

P06-actions-green.png — The successful P06 Actions run, including all 14 service image scans. [Actions run](https://github.com/i243144-aliyah/SCD-Project/actions/runs/47170030445)

P06-conflict-pr.png — PR B shows the merge conflict after PR A changed the same line.

P06-conflict-resolved.png — PR B shows the resolution commit and passing checks.

P07-jenkins-green.png — Jenkins build #4 deployed the merged commit and passed the service readiness and ingress smoke checks.
P07-jenkins-failing.png — Jenkins build #3 failed on purpose and restored the previous deployment images.

P12-networkpolicy.png — Validators timed out to public endpoints while Tool Layer HTTPS and a fresh fetch succeeded.

P13-scouts.png — All three manual Scout Jobs completed and wrote 4 HN, 1 GitHub, and 4 dev.to records to the raw-data PVC.
