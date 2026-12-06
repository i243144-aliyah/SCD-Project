# Idea Generator with Go / No-Go

**CS4032 Software Construction and Development — Semester Project**  
**National University of Computer and Emerging Sciences — SE-A**  
**Team:** Aliyah Ashraf (24i-3144), Eshal Fatima (24i-3152)  
**Repository:** [SCD-Project](https://github.com/i243144-aliyah/SCD-Project.git)  
**Report snapshot:** 6 December 2026  
**Status:** Submission draft; outstanding evidence and implementation items are listed below.

## 1. Summary and project status

The project is an interactive idea discovery and validation system. The implementation uses a React interface, a FastAPI service set, a Kubernetes deployment, public-source ingestion, a knowledge base, rubric-based scorers, a deterministic verdict engine, and AgenticOps services. The repository history supplied by the team records P00–P15 and R1–R5 as merged. On the current `feat/r6-evaluation` branch, human evaluation labels and fine-tuning data are present, and the fine-tuned GGUF was imported into the scorer's model volume and reported loaded by its readiness endpoint.

The deployed stack passed its readiness and ingress smoke checks for all 14 services. Focused regression tests for the recent scorer, validator, and orchestrator changes passed (61 tests); Ruff and mypy also passed in the corresponding recorded checks. However, the latest end-to-end validation did **not** finish successfully: the run ended with status `error`, no verdict, and `Run could not finish`. Therefore this report does not claim that end-to-end validation, evaluation/tuning, monitoring, or final platform hardening is complete.

The report snapshot is from a dirty working tree at commit `01a3cae`. Current uncommitted work has not been committed, pushed, or reviewed as a pull request.

## 2. Architecture and modules

The intended request path is shown below. This is a logical architecture diagram based on the project design; the smoke check verifies service readiness and ingress, not every user workflow.

![Logical architecture: UI and gateway, orchestrator, agents and knowledge services, verdict, storage and telemetry](architecture.png)

The system has 14 deployed service workloads. The key responsibilities are:

| Area | Modules | Responsibility |
|---|---|---|
| User experience | M1 UI, Gateway | Authentication, profiles, discovery and validation interface, streamed run events |
| Workflow | M3 Orchestrator | Discover and Validate state machines; coordinates agents and workflow status |
| Public data | M4 Scouts, M5 Tool Layer | Scheduled/on-demand collection through a controlled egress service |
| Knowledge and analysis | M6 KB, M7 Analyst | Evidence storage and retrieval; niches, trends and gaps |
| Idea generation and scoring | M8 Ideation, M9 Validators, M10 Scorer | Idea agents, computed features, six rubric-based scores, fine-tuned model with fallback |
| Decision and safety | M11 Verdict, M12 Critic | Deterministic verdict rules; evidence checks, objections and guardrails |
| Operations and persistence | M2 Store, M13 AgentOps | PostgreSQL/Redis persistence, run records, traces and operational metrics |

Services are deployed in the `idea-validator` Kubernetes namespace. The UI reaches the API through ingress. The Ollama model service runs on the host as specified by the project topology; the GGUF scorer is mounted from a Kubernetes PVC.

## 3. Verdict design

The verdict engine is plain code: models supply scores and evidence references, but the engine determines the verdict. The six dimensions are demand/pain, competition, differentiation, feasibility, risk, and learning. Each dimension score is on a 0–5 scale and carries confidence and evidence identifiers.

The implemented starting profiles are:

| Profile | Demand | Competition | Differentiation | Feasibility | Risk | Learning |
|---|---:|---:|---:|---:|---:|---:|
| Startup | 25 | 20 | 20 | 15 | 15 | 5 |
| Portfolio | 15 | 15 | 15 | 25 | 10 | 20 |
| Course project | 10 | 10 | 15 | 35 | 10 | 20 |

The score is the weighted sum divided by 5, producing a 0–100 result. Defaults are `T_go=70`, `T_no=50`, and floor `1.5` on the first five dimensions. The configured gates are evaluated before score classification: evidence requires at least three distinct sources on two platforms; feasibility must fit the available hours; blockers fail the risk gate; and a duplicate fails when differentiation is below 3. Confidence combines 70% mean dimension confidence and 30% evidence coverage, with abstention below 0.5. Sensitivity checks vary each weight by 20% and adjust the least-confident score; a changed verdict is marked borderline. Challenge reductions and what-if projections are also defined in the engine configuration.

**Evaluation limitation:** `eval/results/` contains no result files and `eval/baseline.json` is absent. Consequently, no before/after confusion matrices, accuracy, dangerous-error rate, cross-validation, tuned thresholds, or measured real-run worked example can be reported. The latest end-to-end run failed before producing a verdict. The worked example in the project specification is not represented as a result from this deployment.

## 4. Knowledge base

The source connectors include Hacker News, GitHub, and dev.to. The recorded ingestion job added 6 Hacker News cards, 3 GitHub cards, and 4 dev.to cards (13 cards total), and embedded 16 chunks. This demonstrates ingestion from three platforms, but is far below the specification's target of at least 1,500 cards.

The recorded live search request for `portfolio planner` returned HTTP 200 with an empty result list. Earlier ingestion output alone does not establish retrieval quality. The required hand-written 20-query retrieval evaluation, measured retrieval results, and a verified final corpus count have not been produced. More ingestion and a repeatable retrieval evaluation are required before the knowledge base can be considered complete.

## 5. Fine-tuning data and scorer

The repository contains independently labelled evaluation records from both team members and finalized fine-tuning splits:

| Data item | Recorded count | Evidence/status |
|---|---:|---|
| Evaluation candidates labelled by Aliyah | 36 | `eval/labelled/labels_aliyah.jsonl` |
| Evaluation candidates labelled by Eshal | 36 | `eval/labelled/labels_eshal.jsonl` |
| Resolved evaluation ideas | 36 | `eval/labelled/final.jsonl` |
| Reviewed fine-tuning examples | 1,080 records | `data/finetune/checked_eshal.jsonl` |
| Training split | 658 | `data/finetune/train.jsonl` |
| Validation split | 134 | `data/finetune/val.jsonl` |
| Test split | 144 | `data/finetune/test.jsonl` |

The recorded split total is 936 examples. Training settings specify Qwen2.5-1.5B-Instruct, Q4_K_M GGUF export, LoRA rank 16/alpha 32, three epochs, learning rate `2e-4`, batch size 4, gradient accumulation 4, sequence length 2048, and FP16. The team reports completing training in Colab. The resulting GGUF was imported and checksum-verified; the scorer readiness response reported `model_loaded: true` and `finetuned: loaded`.

| Model comparison | Result |
|---|---|
| Base vs fine-tuned vs large model | Not measured in repository evidence |
| Accuracy/MAE, JSON validity, latency and cost | Not available; no comparison result file |
| Example where fine-tuning did not help | Not established; requires measured comparison |

The trained model is excluded from Git. The model checksum recorded during import is `3cf2ef280a9b57f1559785b9869741e5f13e1b060d2e2838f458057d85b12645`.

## 6. AgenticOps and platform

The deployment includes run/event services and `/metrics` endpoints. The recorded smoke test reported readiness for all 14 services and verified ingress routing. Kubernetes model import and the switch to the fine-tuned scorer succeeded. These checks show that the stack and model service start; they do not prove a successful full validation.

The required measured AgenticOps outputs are missing: cost per verdict, per-agent latency percentiles, cache-hit rate, fallback counts, approvals, blocked injections, drift reports, and a dashboard screenshot. No completed evaluation job or `eval/baseline.json` is present.

The current scorer is CPU-bound and serializes dimension requests. A working-session resource observation was approximately 995 MiB after model load and about 1,232 MiB during a slow inference attempt; this was not a controlled load test and is not preserved as a reproducible resource report. `docs/resources.md`, a load test, HPA scale evidence, and a measured requests/limits justification remain outstanding. Historical GitHub Actions and Jenkins screenshots exist, but the final P33 local/hosted pipeline acceptance is not evidenced for the current uncommitted changes.

## 7. Verification evidence

| Check | Result | Evidence |
|---|---|---|
| Focused scorer, validator and orchestrator tests | PASS — 61 passed | `docs/evidence/R6/serialized-scorer-tests.txt` |
| Ruff and mypy | PASS in recorded checks | `docs/evidence/R6/lint.txt`; `docs/evidence/R6/type.txt` |
| Model import and SHA-256 verification | PASS | `docs/evidence/R6/import-r7-p29.txt` |
| Fine-tuned scorer readiness | PASS — model loaded | `docs/evidence/R6/activate-r7-p29.txt` |
| Kubernetes readiness and ingress smoke | PASS — 14 services | `docs/evidence/R6/smoke-r7-p29.txt` |
| KB ingestion backfill | PASS — 13 cards added, 16 chunks embedded | `docs/evidence/R6/kb-ingestion-backfill.txt` |
| Recorded KB search | FAIL for useful retrieval — HTTP 200, empty result | `docs/evidence/R6/kb-search-live.txt` |
| Latest end-to-end validation | FAIL — status `error`, no verdict | `docs/evidence/R6/e2e-r7-p29-serialized.txt` |
| Evaluation/tuning and baseline | PENDING — no output or baseline | `eval/results/` is empty; `eval/baseline.json` absent |
| Drift dashboard, load test, full submission check | PENDING | Not produced |

## 8. Deliverables and remaining work

The project statement's submission package includes the repository; a report of at most 10 pages; the specified screenshot set; a complete AI-use log; at least three short design decision records; and a contribution table signed by both members. The repository link and historical screenshots are available. This draft report, its PDF, an editable Word copy, the screenshot checklist, and an unsigned contribution-table draft are included with the submission files.

The package is **not ready for final submission** until the following are completed and verified:

1. Fix the current end-to-end failure and capture a successful real validation with a verdict, evidence, trace, and completion event.
2. Expand and audit the KB corpus; produce retrieval results for at least 20 queries.
3. Run P30 on the labelled ideas; produce confusion matrices, dangerous-error rate, tuning/held-out results, baseline, model comparison, and a real worked example.
4. Complete P31 behavior tests, drift report, Prometheus/Grafana dashboard, and required screenshots.
5. Complete P32 resource/load measurements, HPA and rollout/rollback evidence.
6. Complete P33 CI/Jenkins acceptance for the current branch.
7. Add at least three actual decision records, complete the AI-use log without placeholders, finish the README and final-check script, and take all screenshots listed as STILL-MANUAL in `docs/screenshots/CHECKLIST.md`.
8. Complete `docs/contribution.md` module/PR attribution and hours, have both members sign it, then have the partner review and submit through GCR.

The PDF is intentionally transparent about missing evidence. It must not be submitted as a claim that the project meets every acceptance criterion until the pending results above are supplied.

**PDF generation deviation:** This PDF was rendered with ReportLab. The P34-prescribed Playwright/Chromium print-to-PDF path was not available in the workspace and has not been run; use that path before claiming strict P34 acceptance.
