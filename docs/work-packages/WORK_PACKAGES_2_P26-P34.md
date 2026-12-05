# WORK PACKAGES P26–P34 (binding: TASKS, TESTS, ACCEPTANCE)

Copy this file to `docs/work-packages/WORK_PACKAGES_2_P26-P34.md`. R1 splits it into one file per work package. Git/PR/routine text is defined in AGENTS.md and the run prompts; ignore anything about it here.

---

## P26 — Labelled evaluation set: tooling and candidate generation

**Read:** guide Section 10 (tuning the verdict); AGENTS.md Section 10 (manual gates).

**Tasks**
1. `jobs/evaluation/make_candidates.py`: generate >= 36 candidate (idea, profile) pairs into `eval/labelled/candidates.jsonl`, using the knowledge base, the analyst gaps and the large model for wording. Cover on purpose: strong gap in a rising niche with ample hours (likely GO); crowded niche clones (likely NO-GO via duplicate); idea too big for a solo student with 20 hours (likely NO-GO via feasibility); thin-evidence niche (INSUFFICIENT_EVIDENCE); middling ideas (PIVOT); ideas with a legal/privacy/ToS risk blocker (NO-GO via risk). Use at least 4 different profiles. Each candidate has {id, title, idea_text, profile, intended_category}. The intended_category is only a hint for balance and is NOT shown to labellers.
2. `jobs/evaluation/label_ui.py`: a local web app (FastAPI + one static HTML page, bound to 127.0.0.1:8765, run with `python -m jobs.evaluation.label_ui --labeller NAME`) showing the idea, the profile and the top retrieved evidence snippets (from kb), with four buttons GO / PIVOT / NO-GO / INSUFFICIENT_EVIDENCE, an optional note, progress counter and resume support. It writes `eval/labelled/labels_<NAME>.jsonl` and NEVER shows the other member's labels. Add a second mode `--review-examples` for P27 (fine-tuning example review) sharing the same code.
3. `jobs/evaluation/resolve_labels.py`: merges two label files; prints agreement and Cohen's kappa; lists disagreements; interactive resolve (or `--resolve-file`) -> `eval/labelled/final.jsonl` with `labelled_by`, `resolved_by`, `note`. Require >= 30 resolved ideas with >= 5 per verdict class, otherwise report what is missing.
4. `eval/labelled/fingerprints.json`: normalised title hash + embedding of every candidate so the training-data builder can exclude them (leakage guard), and `jobs/evaluation/check_leakage.py` to verify.
5. Add this to docs/screenshots/MANUAL_CHECKLIST.md: the labelling is manual (both members, independently).

**Tests:** candidate coverage and balance; label UI API (save/resume, never exposes other labels); resolve logic and kappa on fixtures; leakage checker.

**Acceptance (evidence):** candidates file counts per intended category and per profile; the label UI starts (health OK) and a scripted fake labelling round-trips through it; unit tests.

---

## P27 — Fine-tuning dataset pipeline (M10t)

**Read:** guide Section 6.1; AGENTS.md L2, L17.

**Tasks**
1. `jobs/finetune/build_dataset.py`: examples = (idea, evidence, dimension) for all six dimensions. Idea pool: KB-derived pseudo-ideas (card name + summary, template based, no LLM) plus ideas produced by the ideation service across varied profiles, EXCLUDING anything within similarity 0.9 of `eval/labelled/fingerprints.json` (assert disjoint). Evidence: real retrieval from kb /search and features from validators /features. Draft labels: the LARGE model (qwen2.5:7b-instruct) with the same rubric prompt used at inference, temperature 0, JSON schema. Target >= 360 drafted examples, >= 50 per dimension, and at least 10 per score level 0..5 overall; reach rare levels by controlled evidence perturbation (remove evidence -> low scores/abstain examples, duplicate strong evidence -> high scores) and flag them `augmented: true`.
2. The job is resumable (append-only JSONL with checkpoint), prints progress and ETA, runs in chunks under `timeout` inside the run until done. Estimate the runtime before starting and report it.
3. Hand-check tooling: reuse `label_ui.py --review-examples` (shows idea, evidence, rubric anchors and the draft; buttons Accept / Edit score+confidence / Reject; marks `checked: true`, `checker`). Requirement: >= 60 checked examples (the human does this; MANUAL GATE).
4. `jobs/finetune/finalize_dataset.py` (run after checking): enforces and prints: >= 300 usable examples; >= 60 checked; split by IDEA (70/15/15) with the test split built from checked examples only; no idea in two splits; no leakage with the labelled set; every evidence id exists in kb; JSON valid; chat format exactly as guide 6.1; writes `data/finetune/{train,val,test}.jsonl` plus `data/finetune/README.md` (counts per dimension and level, how it was built).
5. Document the labelling and checking rules in docs/finetune.md.

**Tests:** perturbation logic; idea-level split property; leakage guard rejects an excluded idea; finalize rejects each violation; chat format.

**Acceptance (evidence):** drafted example counts per dimension and per level; a sample of 5 drafted examples; the finalize command run on the drafts in `--dry-run` mode (it must report the missing hand-checks, not pass).

**MANUAL GATE (end of run R6):** print exact instructions for the human: (1) `python -m jobs.evaluation.label_ui --review-examples --labeller <name>` and check at least 60 examples; (2) each member runs `python -m jobs.evaluation.label_ui --labeller <name>` on the candidates; (3) `python -m jobs.evaluation.resolve_labels`; (4) `python -m jobs.finetune.finalize_dataset`; (5) train on Colab/Kaggle with the notebook (P28) and place the GGUF in `models/`. Estimate the time each step takes.

---

## P28 — Training notebook and model evaluation script

**Read:** guide Sections 6.2, 6.3.

**Tasks**
1. `jobs/finetune/train_colab.ipynb` (generate it from `jobs/finetune/train_colab.py` with nbformat so it is reviewable): installs the training stack (verify the current package names and APIs with pip/web before writing; mark anything you cannot verify as `# UNVERIFIED` in the cell), loads `Qwen/Qwen2.5-1.5B-Instruct` in 4-bit (QLoRA), LoRA rank 16, alpha 32, dropout 0.05, learning rate 2e-4, 3 epochs, per-device batch 4 with gradient accumulation 4, max sequence length 2048, cosine schedule, evaluates on val every epoch and logs validation loss, trains only on the assistant tokens, saves the adapter, merges it, exports GGUF (Q4_K_M) named `scorer-lora-v1.gguf`, saves `training_log.json` and `settings.yaml`, and offers a zip download. Keep the numbers in `jobs/finetune/settings.yaml` (committed) and make the notebook read them.
2. `jobs/finetune/README_TRAINING.md`: click-by-click for Colab (free GPU) and Kaggle: upload `train.jsonl` and `val.jsonl`, run all cells, download the zip, put the GGUF into `models/` on the PC, expected duration and common errors.
3. `jobs/finetune/evaluate.py`: runs three models on `data/finetune/test.jsonl` — base (`qwen2.5:1.5b-instruct` via Ollama), fine-tuned (GGUF via llama-cpp-python or an Ollama Modelfile created by the script), large (`qwen2.5:7b-instruct`) — and reports MAE vs the human scores, share within 1 point, valid-JSON rate, share of real evidence ids, mean latency and notional cost per score. Output a markdown table and `eval/results/finetune-compare.json`. Also select the example where fine-tuning helped least or hurt (largest error increase vs base) and write a factual analysis paragraph from the data to `eval/results/finetune-case-study.md`.
4. Pull `qwen2.5:1.5b-instruct` with Ollama if missing (STOP only if disk is short).

**Tests:** notebook generation is deterministic; evaluate.py metrics on fixtures (including invalid JSON and fake ids); Modelfile generation.

**Acceptance (evidence):** run evaluate.py on a tiny fixture test set with the base and large models only (the fine-tuned model comes later) and show the table; notebook file passes `nbformat.validate`.

---

## P29 — Fine-tuned model serving, import Job and fallback (M10)

**Read:** guide Section 6.2; AGENTS.md L14, L15.

**Tasks**
1. scorer backend `finetuned`: llama-cpp-python (verify it builds on the CPU in the image; pin version) loading `SCORER_MODEL_PATH` (default `/models/scorer.gguf`); /ready includes `model_loaded`; schema-constrained generation (grammar/JSON mode if available) and the P19 validation/retry/fallback chain. If the file is missing the service still starts and reports `finetuned: not_available`.
2. PVC `models-pvc` (2Gi) mounted read-only in scorer. `scripts/import_model.sh <path-to-gguf>`: copies the file into the PVC through a helper pod, then runs the Kubernetes Job `k8s/jobs/model-import.yaml` that verifies sha256 and records the model version in a ConfigMap `scorer-model-info`; prints success. Never commit weights.
3. Config: `SCORER_BACKEND=finetuned` once the file exists; `scripts/set_scorer_backend.sh <backend>` switches via ConfigMap and restarts.
4. Measure CPU/memory for the 1.5B Q4 model and set requests/limits (document in docs/resources.md).

**Tests:** backend selection with a stubbed llama-cpp object; missing model path behaviour; fallback chain with the finetuned backend failing; import script dry-run mode.

**Acceptance (evidence):** with no GGUF present: /ready shows not_available and scoring still works through fallback; if `models/scorer-lora-v1.gguf` already exists (human done) run the import, switch backend, score once and show output; otherwise say clearly it is pending.

---

## P30 — Evaluation harness, model comparison and verdict tuning

**Read:** guide Sections 7 (evaluation harness), 10; description Section 6 (report requirements); AGENTS.md Section 10.

**Precondition (manual gate):** `eval/labelled/final.jsonl` exists with >= 30 resolved ideas and, ideally, the fine-tuned GGUF is imported. If the labelled set is missing STOP with instructions. If only the GGUF is missing, run with the fallback backend and say so.

**Tasks**
1. `jobs/evaluation/run_eval.py` + `k8s/jobs/eval-job.yaml`: run the Validate workflow through the orchestrator for every labelled idea with its profile (resumable, bounded concurrency 1–2), collect verdict, score, confidence, stability and the full per-dimension scores/features/gate inputs into `eval/results/scores-<date>.json`. Behaviour checks from traces: tools used, evidence cited on every score, budget respected, injection resisted on poisoned fixtures.
2. Metrics: 4x4 confusion matrix (rows human, columns system), accuracy, per-class precision/recall, and the **dangerous error rate** (system GO where human NO-GO) reported separately. Write `eval/results/eval-<date>.json` and a markdown report.
3. `scripts/tune_verdict.py`: grid search over T_go (60–80, step 2.5), T_no (35–60, step 2.5), floor (1.0–2.5, step 0.25) and the three weight presets (each weight +-5 within sum 100) that recomputes ONLY the engine from the cached `scores-<date>.json` (no model re-runs). Objective: accuracy minus 3x dangerous-error rate. Validate with a seeded 70/30 split (tune on 70, report held-out 30) plus 5-fold cross-validation. Accept new values only if held-out performance is not worse than the defaults; otherwise keep defaults and say so. Write `docs/tuning-report.md` with before/after matrices and the chosen values, apply them to `config/verdict.yaml` (bump the weights/config version), and re-run the engine unit tests.
4. Model comparison: if the GGUF is imported, run the labelled-set verdict pipeline with the `finetuned` backend and with `ollama_large`, compare agreement and latency/cost; combine with `eval/results/finetune-compare.json` into one table for the report.
5. `eval/baseline.json` (agreement, dangerous-error rate, behaviour pass rates) and the real `scripts/check_eval.sh`: runs the eval Job on the cluster, compares with the baseline, exits non-zero if agreement drops more than 5 points or dangerous errors increase. Jenkins uses it nightly (P33).
6. Be explicit in the report about small-sample limits and overfitting risk.

**Tests:** confusion matrix and dangerous-error calculation on fixtures; tuning reproducibility (seed); engine recomputation equals engine output; check_eval comparison logic.

**Acceptance (evidence):** the eval run summary; before/after matrices; tuning report; baseline written; `check_eval.sh` exits 0 against the new baseline.

---

## P31 — Drift reports, dashboard and behaviour tests

**Read:** guide Section 7 (drift reports, dashboard, behaviour tests); AGENTS.md L18–L20.

**Tasks**
1. `jobs/evaluation/drift_report.py` (CronJob after ingestion; also on demand): freshness (card age percentiles per source, hours since last ingestion), niche coverage (cards per niche, niches below a minimum, new/removed niches since the previous report), verdict-distribution shift (total variation distance between the latest eval and the baseline; flag above 0.2), retrieval re-check against the baseline. Output `eval/results/drift-<date>.json` and `.md`; GET /drift/latest on agentops; gauges `drift_flag{type}`.
2. `k8s/monitoring/`: Prometheus (pinned image, scrape all services' /metrics, retention 2 d) and Grafana (pinned, anonymous viewer enabled for local use, provisioned datasource and a dashboard JSON `monitoring/dashboards/idea-validator.json`). Panels: cost per verdict, latency per agent (p50/p95), cache hit rate, fallbacks, approvals, blocked injections, request rate/error rate, pod memory. Enable the monitoring NetworkPolicy (rename the placeholder file). Keep total monitoring memory under 700 Mi. Add missing metrics to the services if a panel has no data.
3. Behaviour tests in `tests/behaviour/` using recorded responses (record once with the real model, replay in tests): scorer returns invalid JSON -> retry -> fallback -> abstain; tool timeout -> retry -> partial result and a clear event; empty source -> scouts handles it; poisoned page -> sanitiser flags it, critic blocks it, and the trace shows NO tool call was made on instructions found in fetched text; budget exceeded -> approval requested; Ideator prompt contains data delimiters. Mark them `behaviour` and include them in the CI `unit-tests` job.
4. Run a few real validations first so the dashboard has data.

**Tests:** drift calculations on fixtures; behaviour suite; manifest validation of monitoring YAML (kubeconform).

**Acceptance (evidence):** drift report for today; Prometheus targets all UP; dashboard screenshot via `scripts/shot.py` (Grafana through port-forward) saved as `dashboard.png`; behaviour tests pass; terminal capture of the drift report `drift-report.png`.

---

## P32 — Resource tuning, autoscaling, security hardening, rollout/rollback demo

**Read:** guide Section 9; description M14 row.

**Tasks**
1. `scripts/load_test.py`: drive realistic load (N validate runs with concurrency 2, 200 search queries, a scout run) while sampling `kubectl top pods` every 5 s; compute requests (about p50) and limits (about peak x 1.5, rounded) per workload; write `docs/resources.md` (table + method); apply to the manifests; verify no OOMKills or restarts; total requests under 6 GB. Show before/after `kubectl top`.
2. HorizontalPodAutoscaler for the gateway (min 1, max 3, CPU 70%), demonstrate scale-up during the load test.
3. Hardening: every workload `runAsNonRoot`, `allowPrivilegeEscalation: false`, drop all capabilities, `readOnlyRootFilesystem` where possible (tmpfs for writable paths), pinned image tags (no latest), probes everywhere, `RollingUpdate maxUnavailable 0 maxSurge 1`, PodDisruption not needed. Ensure ConfigMaps exist for weights/thresholds/floors, rubric versions and budgets (guide Section 9 figure) and Secrets for keys/passwords.
4. `scripts/rollout_demo.sh`: (a) roll the gateway to a new tag and show `kubectl rollout status`; (b) deploy a deliberately bad image (non-existent tag or crashing command) and show the rollout stalling; (c) `kubectl rollout undo` and show the system healthy again with smoke test PASS. Capture evidence for each step.
5. Re-run `scripts/test_networkpolicy.sh` and capture evidence.
6. Terminal-capture screenshots: `rollout`, `rollback`, `networkpolicy`, `all-pods`.

**Tests/Acceptance (evidence):** load test results table; HPA scale event; rollout demo output; network policy test output; `kubectl get pods` all Running; smoke and e2e scripts pass.

---

## P33 — Final CI/CD pipelines

**Read:** guide Section 8; AGENTS.md Section 7.

**Tasks**
1. GitHub Actions `pr-checks.yml` (job ids unchanged: `lint-types`, `unit-tests`, `ui-tests`, `docker-build-scan`, `manifests`): lint-types runs ruff, mypy and `scripts/check_registry.py`; unit-tests runs pytest on all services and libs (not integration), the behaviour tests and the retrieval gate with the pgvector service container and corpus; ui-tests runs Vitest and build; docker-build-scan builds EVERY image (services and jobs) with a matrix and scans with Trivy (fail on CRITICAL; allow a documented `.trivyignore` only for unfixable base-image findings); manifests runs kubeconform over `kustomize build` of k8s/base and k8s/monitoring. Add caching, `concurrency` with cancel-in-progress, least-privilege `permissions`, timeouts. Run each command locally and show results.
2. Jenkinsfile final: stages Checkout, Build (tag = 7-char SHA), Push, Deploy, Smoke, Rollback-on-failure (`kubectl rollout undo` for the deployments changed in this build), and a nightly Eval stage (`when { triggeredBy 'TimerTrigger' }`) that runs `scripts/check_eval.sh` and archives `eval/results/*`; deploy stages only for `main`; parameters `FORCE_SMOKE_FAIL` and `SKIP_EVAL`; `post` blocks. Lint it with the live Jenkins linter and run `scripts/ci_local.sh` (including a forced smoke failure to prove the rollback).
3. Make sure Jenkins reads secrets only from Jenkins credentials, never from the repo.
4. Update docs/runbook.md (deploy, rollback, nightly evaluation, how to read the dashboard).

**Acceptance (evidence):** local equivalents of every job pass; Jenkins linter OK; ci_local green and forced-failure rollback demo; list of job ids unchanged.

---

## P34 — Documentation, report and submission pack

**Read:** description Section 6 (submission) in full; guide Sections 11, 12.

**Tasks**
1. README.md: complete, tested step-by-step from a clean machine to a running system (prerequisites for WSL2/Ubuntu, `.env`, cluster, build, deploy, seed data from the snapshot, run the UI, run tests, run the evaluation, Jenkins). Verify every command you list by running it (or marking it clearly if it was verified earlier in the project).
2. Decision records in `docs/decisions/` (template of guide 11.1, >= 5 total, using REAL measured numbers): 001 hybrid search (exists), 002 verdict decided by code not by a model, 003 hand-written orchestrator state machine instead of a framework, 004 Ollama on the host with NetworkPolicy exceptions, 005 pgvector instead of a separate vector database, plus 00x challenge semantics if present. Each has an "AI use" line.
3. Report `docs/report/report.md` and PDF `docs/report/report.pdf` (<= 10 pages not counting screenshots), with the sections required by description Section 6: summary and changes from the architecture; modules and architecture figure (generate it with `scripts/make_figures.py`); verdict design (gates, weights, thresholds, rubrics, tuning results with before/after confusion matrices, one worked example from a REAL run); knowledge base (sources, card counts, retrieval results); fine-tuning (data, settings, comparison table, one case where it did not help); AgenticOps results (cost per verdict, latency per agent, cache hit rate, fallbacks, approvals, blocked injections, drift); platform (pipeline, Kubernetes design, how requests and limits were measured); known limits and next steps. Fill tables from `eval/results/*.json` with a script (`scripts/build_report_tables.py`); never type numbers by hand. Build the PDF with Playwright/Chromium print-to-PDF from the generated HTML; report the page count.
4. `docs/screenshots/CHECKLIST.md` mapping EVERY screenshot required by description Section 6 to a file and a status: AUTO-DONE, MANUAL-DONE-EARLIER (protected main/PR checks, conflict PR, green/failing Actions, green/failing Jenkins) or STILL-MANUAL with exact URLs/steps. Create any missing automatic screenshots now.
5. AI-usage log: verify every run has rows and no empty required column; print the table; contribution table draft `docs/contribution.md` filled from git and GitHub data (`git shortlog -sn`, `gh pr list --state merged --json author,reviews,title`): modules owned (from commit paths), PRs authored/reviewed per member; leave hours and signatures blank for the humans.
6. `scripts/final_check.sh`: verifies the repository contains everything in description Section 6.1 (Dockerfiles, workflows, Jenkinsfile, k8s/, fine-tuning data and scripts, rubrics, evaluation sets, README), runs lint/type/tests, checks all pods Running, runs `scripts/e2e_full.sh`, and prints a final PASS/FAIL table with anything still pending.

**Acceptance (evidence):** final_check output; PDF page count; checklist file; contribution draft.
**MANUAL (hand over in the report):** read and correct the report, take any STILL-MANUAL screenshots, fill hours, both members sign `docs/contribution.md`, and submit through GCR.
