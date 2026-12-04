# KB ingestion

Scouts write public API captures and per-run manifests to the raw PVC. The daily
ingestion Job reads complete JSONL lines from that PVC and stores cards, source
links, chunks and 384-dimensional embeddings in PostgreSQL. It runs at 03:15 UTC.
A source commits in one transaction. The advisory lock serializes concurrent
writers, including snapshot restore.

## Normalization

- The canonical URL lowercases the hostname, removes fragments, default ports,
  and tracking parameters including `utm_*`, `gclid` and `fbclid`. It keeps
  all other query parameters. The card ID uses the first eight hex digits of
  its SHA-1 hash. An ID collision is counted separately.
- The first sentence supplies the one-liner. A sentence matching the complaint
  lexicon supplies the problem. An explicit “built for”, “designed for” or
  “intended for” phrase supplies the customer. Unknown fields remain NULL.
- Exact URL matches retain source provenance. For same-source near duplicates,
  normalized titles must have a sequence similarity of at least 0.9 and first
  chunk vectors must have cosine similarity above 0.95. Those captures are also
  linked to the retained card. Drop counts and reasons are stored by source.
- Chunks contain up to 120 whitespace-separated words with 20 words of overlap.
  The lexicon matches “I wish”, “annoying”, “frustrating”, “looking for”,
  “alternative to” and “doesn't support” case-insensitively. Other chunks inherit
  the Scout classification. The job compares the SHA-256 hash of each chunk
  before embedding it. Capture dates come from the raw file and its Scout
  manifests because individual Scout records do not carry a fetch timestamp.

The KB image contains the CPU-only encoder and the weights for
`BAAI/bge-small-en-v1.5` at revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`.
The runtime uses local files with Hugging Face offline mode. Optional LLM
enrichment is deferred.

## Run on minikube

Apply the manifests with `scripts/deploy.sh <tag>`. The KB Deployment runs
Alembic before it starts. The ingestion pods share KB's database network policy,
and the KB API Service selects only API pods.

```sh
kubectl --context idea-validator -n idea-validator create job \
  --from=cronjob/kb-ingestion kb-ingestion-manual
kubectl --context idea-validator -n idea-validator logs -f job/kb-ingestion-manual
```

The standalone Job manifest is `k8s/jobs/kb-ingestion.yaml`. Set its
`ingestion` container to the deployed SHA-tagged KB image before applying it.
The same entry point is also the default command of `jobs/ingestion/Dockerfile`
when built with `--build-arg KB_IMAGE=idea/kb:<tag>`.

`scripts/snapshot_cards.sh` writes a versioned gzip JSONL file with card rows,
provenance and chunk text. `scripts/restore_snapshot.sh <file>` runs in a
temporary 1 CPU / 1.5 Gi pod and re-embeds missing chunks. Restore preserves
existing cards and provenance and aborts if card or chunk content conflicts. It does not restore niche statistics
or ingestion history. Only snapshots under 25 MB should be committed.

## Tests

`pytest jobs/ingestion -q` runs the deterministic tests. Set
`KB_TEST_ADMIN_DSN` to a disposable pgvector Postgres instance to run
`pytest jobs/ingestion -q -m integration`. The integration test creates and
drops its own database and uses test vectors. The cluster jobs exercise the
real encoder. They log wall time and process peak RSS.

The `chunks_embedded` counter counts text inputs sent to the encoder. Identical
text in a single batch shares one encoder input.

## P14 cluster measurement

The initial backfill ingested 2,212 cards and 2,911 chunks from 2,221 raw rows
in 170.53 seconds. Process peak RSS was 822.7 MiB and a live pod sample showed
983 millicores and 607 MiB. The Job requests 250m CPU and 512 MiB, with limits
of 1 CPU and 1.5 GiB. The repeat run took 0.73 seconds, peaked at 75.8 MiB,
and sent no text to the encoder.
