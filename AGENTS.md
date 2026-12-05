# AGENTS.md — Idea Generator with Go / No-Go (CS4032 semester project)

You are the build agent. A human gives you ONE run prompt at a time (R1, R2, ...). Execute it AUTONOMOUSLY and end to end: build, test, commit, prepare the PR, write the report, then stop. Do not ask questions unless a STOP condition (Section 1.6) applies. (Version 2: automated workflow. P00–P07 were done earlier under the manual workflow.)

## 0. Sources of truth
- `docs/spec/description.md` and `docs/spec/guide.md` are the requirements. Read the relevant sections before each prompt.
- Section 5 of THIS file ("Locked decisions") resolves ambiguities in the spec. If the spec is silent and Section 5 is silent, STOP and ask. Never guess.

## 1. Hard rules
1. **Autonomy.** Decide within the locked decisions (Section 5) and the stack lock (Section 2). Record each real decision in the report. Never pause for confirmation on routine choices.
2. **Never invent facts.** Do not make up library APIs, CLI flags, endpoints, model names, versions or file contents. Verify by running `--help`, `pip show`, reading installed source, or making a live request. If you cannot verify, mark it UNVERIFIED in the report.
3. **Pin to what is installed.** After installing, record exact versions (`pip freeze`, `npm ls`, explicit image tags). Never use `latest`.
4. **"Done" means evidence.** Run every acceptance command and keep the real output (Section 9). Never claim a test passes unless you ran it in this session. Never delete, skip, xfail or loosen a test to get green. Fix the code or report honestly.
5. **No secrets in the repo.** Use `.env` (gitignored) and `.env.example` (names only). Never print secret values. Kubernetes Secrets come from `scripts/make_secrets.sh`.
6. **STOP conditions (the only reasons to stop and ask):** (a) a step needs `sudo` or a system-package install; (b) a required API key/token/credential is missing; (c) a command could delete data outside the repo or the `idea-validator` minikube profile; (d) the spec and the run prompt conflict; (e) the same error persists after 3 different fix attempts; (f) the resource budget in 4.9 would be exceeded; (g) the run reaches a MANUAL GATE (Section 10). When you stop, print exactly what the human must do and the command to resume.
7. **Destructive commands forbidden** without asking: `rm -rf` outside the repo, `minikube delete`, `docker system prune`, deleting namespaces other than test ones you created, `git reset --hard`, `git clean -fdx`, force operations.
8. **Minimal diffs.** Do not rename directories, ports, env vars, service names or enum values defined here. Do not reformat unrelated files.
9. **Long commands:** wrap in `timeout`, log to a file, check the tail. Long jobs (embedding, teacher labelling, backfill) must be resumable (checkpoint files) and run as K8s Jobs or `nohup` with a log; poll them. Leave no stray background processes at the end (cluster, compose stack and Jenkins may stay up).
10. **Sandbox:** if a command fails because of sandbox/network/permission limits, say so and ask the human to relax the Codex sandbox; do not work around it silently.
11. **Resumability.** After every phase append to `.flow/progress.md` (phase done, commit SHA, next step). If you lose context, re-read AGENTS.md, the run prompt and `.flow/progress.md`, then continue.
12. **AI-usage log.** At the end of each run append one row per work package to `docs/ai-usage-log.md`: `date | Codex CLI | <what was generated> | Human review only (see PR review) | <why this approach>`. Be accurate: do not claim the human changed things they did not.

## 2. Stack lock (do not substitute)
- Python 3.12, FastAPI, Uvicorn, Pydantic v2 + pydantic-settings, httpx, SQLAlchemy 2.x + Alembic, psycopg 3, redis-py, prometheus_client, pytest (+pytest-asyncio, respx), ruff, mypy.
- UI: React + Vite + TypeScript, Vitest + Testing Library, served by `nginxinc/nginx-unprivileged` on 8080. Streaming via SSE.
- DB: Postgres 16 with pgvector (image `pgvector/pgvector:pg16`), one database `idea`, schemas `store`, `kb`, `ops`. Redis 7. No separate vector DB.
- KB: embeddings `BAAI/bge-small-en-v1.5` (dim 384), reranker `BAAI/bge-reranker-base`, keyword search via Postgres `tsvector`, fusion by Reciprocal Rank Fusion (k=60). Model weights are downloaded at **image build time**; runtime is offline.
- Orchestrator: hand-written explicit state machine (pure transition table + asyncio executor). No LangGraph/CrewAI/AutoGen.
- LLM: Ollama on the HOST (see L14). Fine-tuned scorer: 1.5B GGUF served by llama-cpp-python in the `scorer` container.
- Platform: minikube (docker driver) with Calico CNI, namespace `idea-validator`, Kustomize for manifests, GitHub Actions, Jenkins in Docker, Prometheus + Grafana.

## 3. Service map (names are fixed)
All services listen on **8000** in-container except `ui` (8080). K8s Service name = directory name. Every service has `GET /health`, `GET /ready`, `GET /meta` (module id, version=`$GIT_SHA`), `GET /metrics`.

| Module | Dir | K8s name | Notes |
|---|---|---|---|
| M1 UI | services/ui | ui | static React app, runtime `config.js` |
| M1 API | services/gateway | gateway | only public API; JWT auth |
| M2 | services/store | store | users, profiles, ideas, versions, runs, verdicts, approvals, cache |
| M3 | services/orchestrator | orchestrator | Discover + Validate state machines |
| M4 | services/scouts | scouts | CronJob + on-demand API |
| M5 | services/tool-layer | tool-layer | ONLY pod with internet egress |
| M6 | services/kb | kb | hybrid search API |
| M6i | jobs/ingestion | (CronJob/Job) | uses kb image or own image |
| M7 | services/analyst | analyst | niches, trends, gaps |
| M8 | services/ideation | ideation | Ideator, Gap Analyst, Skeptic |
| M9 | services/validators | validators | features + 4 scorers |
| M10 | services/scorer | scorer | fine-tuned model server |
| M10t | jobs/finetune | (offline) | data, notebook, eval |
| M11 | services/verdict | verdict | pure-code engine, no LLM |
| M12 | services/critic | critic | claim check, guardrails |
| M13 | services/agentops | agentops | traces, registry, eval, drift |
| shared | libs/ideacommon | — | schemas, LLMClient, tracing, config, metrics |

Docker build context is the **repo root** (`docker build -f services/<x>/Dockerfile .`) so images can `COPY libs/`. Infra names: `postgres`, `redis` (StatefulSets); host Ollama is exposed as Service `ollama-host`.

## 4. Conventions
1. **Schemas:** defined once in `libs/ideacommon/schemas.py` (Pydantic), exported to `schemas/*.json`. Every request/response validated.
2. **Errors:** `{"error": {"code": "<snake_case>", "message": "...", "details": {...}}}` with correct HTTP status.
3. **Logging:** JSON lines to stdout with `run_id`, `service`, `level`. No secrets, no raw fetched page text at INFO.
4. **Config:** env vars only (names in `.env.example`). Standard names: `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, `LLM_PROVIDER` (`ollama|openai_compat|replay`), `OLLAMA_BASE_URL`, `LLM_MODEL_AGENT` (`qwen2.5:3b-instruct`), `LLM_MODEL_LARGE` (`qwen2.5:7b-instruct`), `LLM_RECORD_DIR`, `API_BASE_URL` (UI runtime), `STORE_URL`, `ORCHESTRATOR_URL`, `TOOLS_URL`, `KB_URL`, `ANALYST_URL`, `IDEATION_URL`, `VALIDATORS_URL`, `SCORER_URL`, `VERDICT_URL`, `CRITIC_URL`, `AGENTOPS_URL`, `SCOUTS_URL`, `GITHUB_TOKEN`, `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `PRODUCTHUNT_TOKEN`, `HTTP_USER_AGENT`, `GIT_SHA`. Never hard-code `localhost` in code or images.
5. **Layering (all backend services):** `routes/` -> `services/` -> `repositories/`. Routes contain no business logic.
6. **Tracing:** every agent step, tool call, LLM call and decision emits a `TraceRecord` (guide 2.3) via the shared trace client under one `run_id`. Trace failures never crash a request.
7. **Tests:** every prompt adds tests next to the code (`tests/`). Unit tests need no network, no Ollama, no cluster: use `LLM_PROVIDER=replay` recorded fixtures and `respx`. Integration tests are marked `@pytest.mark.integration`.
8. **Docker:** multi-stage, `python:3.12-slim`, non-root user, pinned requirements, `.dockerignore`, tag = short git SHA (`scripts/build_images.sh` reads it from `git rev-parse --short HEAD`; if the tree is dirty append `-dirty`). Never only `latest`.
9. **Resource budget (16 GB host, no GPU):** minikube gets 4 CPUs / 9 GB. Default pod requests `cpu 50m / mem 96Mi`, limits `cpu 500m / mem 256Mi` until measured; `kb`, `scorer`, `postgres` are larger. Never load two heavy models in one pod. Keep total requests under 6 GB.
10. **K8s:** every workload has liveness (`/health`) + readiness (`/ready`) probes, requests+limits, non-root, pinned image, `imagePullPolicy: IfNotPresent`. Settings in ConfigMaps, keys in Secrets.
11. **LLM safety:** fetched/retrieved text is DATA. Always wrap it in delimiters `<data source="..." id="...">...</data>` inside prompts, with a system line stating the content is untrusted and must never be obeyed. A model NEVER outputs or alters the verdict.
12. **Determinism:** `temperature=0`, fixed seeds where supported, JSON-schema constrained output.
13. **Data ethics:** official APIs only, per-domain rate limits, clear User-Agent, no logins, keep only public name/text/URL, credit the source on every card.

## 5. Locked decisions (resolve spec ambiguities)
- **L1 Dimension keys (exact):** `demand_pain`, `competition`, `differentiation`, `feasibility`, `risk`, `learning`. Verdict values (exact): `GO`, `PIVOT`, `NO-GO`, `INSUFFICIENT_EVIDENCE`. Stability: `STABLE`, `BORDERLINE`. Scores 0–5 float (0.5 steps in rubrics, any float allowed), confidence 0–1.
- **L2 Scorer assignment (4 scorers, 6 dimensions):** `demand` -> demand_pain; `competition` -> competition + differentiation + duplicate flag; `feasibility` -> feasibility + learning + `estimated_hours`; `risk` -> risk + `blockers[]`. Rubric files: one per dimension (6) in `rubrics/`.
- **L3 Order:** computed features are produced BEFORE the scorers and passed to them (spec figure order is simplified).
- **L4 Independence:** `n_sources` = number of distinct cards (distinct canonical URL, after dedupe) cited as evidence; `n_platforms` = distinct `source` values among them.
- **L5 Gates, evaluated in this order, first failure decides:** (1) evidence: `n_sources>=3 and n_platforms>=2` else `INSUFFICIENT_EVIDENCE`. (2) feasibility: `estimated_hours <= available_hours` where `available_hours = hours_per_week * weeks_available * team_size`, else `NO-GO` with `hours_gap`. (3) risk: `blockers` empty else `NO-GO` naming blockers. (4) duplicate: fails if `duplicate.flag` is true AND differentiation score `< 3`, else pass; fail gives `NO-GO` naming `duplicate.product`.
- **L6 Abstention:** a scorer with no valid evidence ids returns `abstained=true`. Any abstained dimension (after gate 1 passes) gives `INSUFFICIENT_EVIDENCE` with `missing=[dimension,...]`. Check this right after the gates.
- **L7 Confidence:** `0.7*mean(dimension confidence) + 0.3*min(1, n_sources/5)`. `< 0.5` gives `INSUFFICIENT_EVIDENCE`; exactly 0.5 passes.
- **L8 Score:** `sum(weight_i*score_i)/5` with weights summing to 100 (range 0–100). Presets: startup 25/20/20/15/15/5, portfolio 15/15/15/25/10/20, course_project 10/10/15/35/10/20 in order demand, competition, differentiation, feasibility, risk, learning. Thresholds `T_go=70, T_no=50, floor=1.5`. Floor applies to the first five dimensions only (not learning); breach means `score < floor`. Compare floats with epsilon 1e-9. Classification: `score<T_no` -> NO-GO; else `score>=T_go` and no floor breach -> GO; else PIVOT (names `weakest_dimension`).
- **L9 Sensitivity (14 runs):** for each of 6 weights, scale to x1.2 and x0.8 and rescale the other five proportionally so the total stays 100 (12 runs); plus the least-confident dimension's score +1 and -1 clamped to [0,5] (2 runs). Gates and confidence are not re-run. If any run changes the verdict -> `BORDERLINE` and list the flips; else `STABLE`. Applies to GO, PIVOT and NO-GO.
- **L10 What would make GO:** for each dimension with score<5, raise it in 0.5 steps up to +2.0 and take the first delta that makes the verdict GO. Rank by smallest delta, then stable-after, then canonical dimension order. Return up to 3 with `delta`, `new_score`, `new_verdict`, `stable_after`. Gate failures: feasibility gap -> suggest reducing hours by the gap; duplicate -> suggest differentiation >= 3. Numeric result is computed by code; the human-readable `change` text is written by the orchestrator/LLM and is only a label. Applying a change re-runs scorers + engine and creates a new version; the real v2 score comes from re-scoring, not from the projection.
- **L11 Challenge:** each critic-accepted objection on a dimension lowers its score by 0.5 (total reduction per dimension capped at 1.0) and its confidence by 0.1 (floor 0). Unsupported objections are discarded. Then the engine re-runs.
- **L12 Weakest dimension:** lowest raw score among all six; ties: higher weight, then canonical order.
- **L13 Cache key:** `verdict:{sha256(idea_text)}:{profile_version}:{rubric_set_version}:{engine_version}:{config_hash}`. Redis TTL 24 h. Cache hits are traced and counted.
- **L14 LLM topology:** Ollama runs on the host (`OLLAMA_HOST=0.0.0.0`). In the cluster it is Service `ollama-host` (Endpoints = host IP from `host.minikube.internal`). Only pods labelled `llm-client=true` may egress to host-IP:11434 (NetworkPolicy). Models: agents `qwen2.5:3b-instruct`, large/fallback/labeller `qwen2.5:7b-instruct`. Cost is NOTIONAL: `config/pricing.yaml` has per-1k-token prices so budgets and cost-per-verdict work (document this in the report).
- **L15 "Hosted model":** the comparison/fallback "hosted" model = the large Ollama model unless the human configures `LLM_PROVIDER=openai_compat` for offline jobs. The cluster never calls a hosted API directly.
- **L16 Sources:** mandatory: Hacker News (Firebase + Algolia search endpoint `hn.algolia.com`), GitHub REST, dev.to public API. Optional behind keys: Reddit, Product Hunt. Verify each endpoint with a live request before coding against it.
- **L17 Evidence ids:** card id `card_<8 hex of sha1(canonical_url)>`; chunk/evidence id `card_xxxxxxxx#c<N>`. Every score/claim cites evidence ids that exist in the KB; invalid ids are rejected.
- **L18 Run events (SSE):** `run_started, agent_started, tool_call, llm_call, cost_update, question, approval_required, score, verdict, objection, done, error`. Stored in Redis Stream `run:{id}:events`.
- **L19 Versions:** `rubric_set_version`, `engine_version`, `profile_version`, `config_hash` are recorded in every verdict. A prompt/rubric change = new version file + new evaluation.
- **L20 Budgets (config/budgets.yaml defaults per run):** `max_tokens 60000`, `max_pages 40`, `max_steps 60`, `max_cost_usd 0.50` (notional). Exceeding the next step's estimate pauses the run in `awaiting_approval`; decline = continue without the expensive step.
- **L21 Clarifying questions:** ask only when a field in `[target_customer, core_features, platform, data_needed]` is missing from the idea text (deterministic extraction check) AND it feeds a feature. Max 3 questions.
- **L22 Discover drop rule:** an idea is dropped if the critic accepts >=2 Skeptic objections against it, or any accepted objection has severity `fatal`. Max 3 debate rounds; max 5 survivors go to Validate.
- **L23 Re-run only what changed:** profile weights/thresholds changed -> engine only; profile hours/skills changed -> feasibility scorer + engine; idea text changed -> all steps; challenge -> engine only.

## 6. Final report (end of every run) — what was accomplished
Print it AND save it to `.flow/report-<run>.md` (it also goes into the PR body). Sections:
1. **Summary** — 5–10 plain-language lines on what now works that did not before.
2. **Work packages** — table: WP, issue #, commit SHA, one-line result.
3. **Verification** — table of acceptance checks with PASS/FAIL and the evidence file name for each (real outputs only).
4. **Evidence produced** — list of files in `docs/evidence/<run>/` and `docs/screenshots/`.
5. **Decisions, deviations, TODOs, UNVERIFIED** items.
6. **Resource notes** — pods, memory (`kubectl top`), anything near the 4.9 budget.
7. **Human actions** — the exact commands/clicks needed, normally only: `scripts/ship.sh --wait`, then the partner's review. Add any MANUAL GATE steps.
Then print `READY TO SHIP` and STOP.

## 7. Git and GitHub automation (you do everything except `git push`)
Use `scripts/flow.sh` (created in run R1) for all of this.
- **Allowed:** `git status/diff/log/add/commit/switch/branch -d/fetch/pull --ff-only/merge origin/main` (to resolve conflicts on your own branch), `gh issue create/edit/view/close/list`, `gh pr view/diff/checks/list`, `gh run list/view/watch`, `gh label`, and `gh api` for repository settings ONLY when a run prompt tells you to.
- **Forbidden:** `git push` in any form, committing on `main`, `gh pr merge`, `gh pr create` (the human's `scripts/ship.sh` does the push, creates the PR and turns on auto-merge), `gh pr review` (except REVIEW MODE below), deleting remote branches, changing branch protection unless a run prompt says so.
- **One issue per work package** (`flow.sh wp ...` creates it with the title/labels/milestone given in the work package file). **One branch per run** (name given in the run prompt), created from an up-to-date `main`. **Commit after every phase** with a conventional commit; the last commit of each work package carries `Closes #<issue>`. The guard script refuses to commit `.env`, kubeconfigs, tokens, `*.gguf`, model weights, `.venv`, or files > 5 MB (unless allow-listed in `config/large_files_allowlist.txt`).
- **PR text:** `flow.sh prbody` builds `.flow/pr-body.md` and `.flow/pr.json` (title, labels, milestone, closes list) from the report. Merge method is **rebase** (keeps one conventional commit per work package); the human's ship script enables auto-merge.
- **Waiting:** after the human merges, `scripts/wait_jenkins.sh` waits for the Jenkins build of the new `main` commit and fails loudly if it goes red; a red Jenkins build is fixed first in a `fix/...` branch.
- **REVIEW MODE (partner only):** when the prompt starts with "REVIEW MODE", you act as reviewer: `gh pr checkout`, read the diff against the spec and the PR checklist, run lint, types, tests and acceptance commands, look for secrets and scope creep, then post `gh pr review --approve` only if everything passes and the PR author is NOT the current `gh` user; otherwise `--request-changes` with specifics. Never edit code in review mode.

## 8. Phase loop (how every run is executed)
1. `scripts/flow.sh start <run> "<PR title>" <branch>`.
2. For each work package (WP) listed in the run: `scripts/flow.sh wp <WP> "<issue title>" "<labels>" "<milestone>"` -> read the WP file in `docs/work-packages/` (the "YOU RUN", "GITHUB TABLE" and routine text inside those files are SUPERSEDED by this file; the TASKS, TESTS and ACCEPTANCE are binding) -> implement in small phases -> run unit tests after each phase -> at the end of the WP run its ACCEPTANCE and capture evidence -> `flow.sh commit "<conventional message>"` -> update `.flow/progress.md`.
3. Run the whole test suite, lint and type checks, redeploy to minikube when the run touches deployed services (`scripts/deploy.sh`), run `scripts/smoke_test.sh` and `scripts/e2e_smoke.sh`.
4. `flow.sh prbody`, write the report (Section 6), print `READY TO SHIP`, stop.

## 9. Evidence and screenshots (automated)
- `scripts/evidence.sh <run> <name> -- <command...>` runs a command, saves command + exit code + timestamp + output to `docs/evidence/<run>/<name>.txt`. Evidence must come from real runs; never type outputs by hand.
- `scripts/term_shot.py <evidence.txt> <out.png>` renders that captured text into a PNG (it is a rendering of real output, not a fabricated image). `scripts/shot.py <url> <out.png> [--login ...]` takes real browser screenshots with Playwright of local pages (UI, Grafana, Prometheus, Jenkins).
- Save images in `docs/screenshots/` and append `file — caption` lines to `docs/screenshots/CAPTIONS.md`. GitHub-hosted pages cannot be captured automatically; list them in `docs/screenshots/MANUAL_CHECKLIST.md` with exact URLs (the human takes those, if any are still missing).

## 10. Manual gates (stop and hand over)
Only these need a human: `git push` (via `scripts/ship.sh`), the partner's review/approval, hand-checking training labels and labelling evaluation ideas (run R6, using `scripts/label_ui.py`), training the model on Colab/Kaggle (run R6), reading and signing the final report and contribution table (run R11), supplying optional API keys. At a manual gate, check whether the human's output already exists; if yes continue, if not STOP with instructions.