# M4 — Scout Agents

Scouts sends all HTTP requests to the internal Tool Layer `/fetch` endpoint.
The API and CronJobs share the `raw-data` claim. Public records are appended to
`/data/raw/<source>/<UTC-date>.jsonl` and each invocation appends a line to
`/data/raw/manifests.jsonl`.

Native source IDs and canonical URLs are checked under a shared file lock before
appending. Tool Layer relays candidate IDs and URLs to a read-only KB membership
check. If the future `kb.card_sources` table is absent, the check returns no
matches. If the KB lookup fails, Scouts preserves previous writes and reports
an error for the affected page. Author handles are omitted.

HN uses the last six hours by default. GitHub and dev.to use the last twelve.
GitHub queries public repositories created after the date cutoff and checks
feature-related issues in repositories with at least 100 stars when room remains.
dev.to rotates through the configured tags and post-filters against the exact
timestamp cutoff. Backfill defaults to 30 days and honors `SCOUT_MAX_PAGES`
across page attempts, including retries. The shared PVC stores the failure
circuit state per source. Exhausted page failures count toward the threshold.
The API exports persisted error totals from both CronJobs and on-demand runs at `/metrics`. Reddit and Product Hunt require their configured
credentials before Scouts will request a page.

## Run and verify

On-demand requests use `POST /scout` with `source` and `mode`, and optional
`query`, `since` (an RFC 3339 timestamp), `limit`, and `run_id`. The JSON
response includes added and skipped records, errors, pages used, status, and
the manifest path. The running Deployment supports this operator CLI:

```bash
kubectl --context idea-validator -n idea-validator exec deployment/scouts -- \
  python -m src.cli --source hn --mode incremental --limit 6
```

The scheduled templates use the same CLI. To trigger one run per source and
view the acceptance evidence, run:

```bash
for source in hn github devto; do
  kubectl --context idea-validator -n idea-validator create job \
    --from="cronjob/scout-$source" "scout-$source-manual"
done

kubectl --context idea-validator -n idea-validator wait --for=condition=complete \
  job/scout-hn-manual job/scout-github-manual job/scout-devto-manual --timeout=180s

kubectl --context idea-validator -n idea-validator get cronjob,jobs
kubectl --context idea-validator -n idea-validator exec deployment/scouts -- sh -ec \
  'wc -l /data/raw/hn/*.jsonl /data/raw/github/*.jsonl /data/raw/devto/*.jsonl /data/raw/manifests.jsonl'
```

If the manual Jobs already exist, reuse their output or choose a unique suffix.
For the screenshot, include the CronJob and Job table and each source's raw
file count in the same terminal.
