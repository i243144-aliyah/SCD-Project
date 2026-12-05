# RUNS R1–R11 — autonomous build plan from P16 onward

You finished P00–P15. The remaining 19 prompts (P16–P34) are now **11 autonomous runs**. Codex creates the GitHub issues and the branch, writes the code, tests, deploys to minikube, commits after every phase, captures screenshots, builds the PR text and prints a report. **You only push.** Your partner approves by pasting one short prompt into their own Codex.

The old files `PROMPTS_A` and `PROMPTS_B` are obsolete from now on (keep them for history). `AGENTS.md` (version 2) is the rulebook.

---

## 0. One-time setup before R1 (about 10 minutes)

1. **Copy `AGENTS.md`** (the new version) to the repo root, replacing the old one.
2. **Copy the two work-package files** into the repo: `docs/work-packages/WORK_PACKAGES_1_P16-P25.md` and `docs/work-packages/WORK_PACKAGES_2_P26-P34.md`. (Codex splits them into one file per work package in R1.)
3. **Add three kinds of values to `.env`** (never commit it). R1 adds the names to `.env.example`:
   - `GH_PARTNER_USER=<your partner's GitHub username>`
   - `JENKINS_URL=http://127.0.0.1:8081`, `JENKINS_USER=<admin user>`, `JENKINS_PASSWORD=<admin password>` (the same admin credentials you used to log in to Jenkins)
4. **Partner machine:** your partner clones the repo, runs `gh auth login` with THEIR account, and has Codex open in the repo with `AGENTS.md`. They never run the builds, only the review prompt.
5. Make sure the cluster is up (`minikube start -p idea-validator`) and Ollama is running. The preflight script also tries to start the cluster.
6. Open Codex in the repo root with a sandbox that allows Docker, kubectl, gh and network (full access with approval on request).

## 1. What you do for each run (3 steps)

1. Paste the run prompt into Codex. Wait. (It works for a long time: that is normal.) It ends with **READY TO SHIP** and a report.
2. In your terminal: `scripts/ship.sh --wait`. It pushes the branch, opens the PR (assigned to you, partner as reviewer), turns on auto-merge, and then waits.
3. Tell your partner the PR number. They paste into their Codex: `REVIEW MODE: review PR #<number>`. When approved and checks are green the PR merges by itself, `ship.sh --wait` finishes after the Jenkins build of `main` turns green, and you start the next run.

If something goes red: paste **FIX CI** or **FIX JENKINS** (below) into Codex, wait for READY TO SHIP, run `scripts/ship.sh --wait` again.

## 2. Run table

| Run | Work packages | Author / Reviewer (alternate) | Branch | PR title |
|---|---|---|---|---|
| R1 | tooling + P16 + P17 | B / A | `feat/r1-analyst-agentops` | `feat(analyst,agentops): add tooling, niche analyst, tracing, budgets, registry and replay` |
| R2 | P18, P19 | A / B | `feat/r2-critic-scorer` | `feat(critic,scorer): add guardrails, claim checking, rubrics and scorer service` |
| R3 | P20, P21 | B / A | `feat/r3-validators-orchestrator` | `feat(validators,orchestrator): add features, four scorers and validate workflow` |
| R4 | P22, P23 | A / B | `feat/r4-ideation-discover` | `feat(ideation,orchestrator): add idea agents, discover workflow, challenge, what-if and compare` |
| R5 | P24, P25 | B / A | `feat/r5-ui` | `feat(ui): add full interface with live progress, verdict card, challenge and what-if` |
| R6 | P26–P29 | A / B | `feat/r6-finetune-pipeline` | `feat(finetune): add labelling tools, dataset pipeline, training notebook and model serving` |
| R7 | P30 | B / A | `feat/r7-eval-tuning` | `feat(eval): add evaluation harness, model comparison and verdict tuning` |
| R8 | P31 | A / B | `feat/r8-drift-dashboard` | `feat(agentops): add drift reports, dashboard and behaviour tests` |
| R9 | P32 | B / A | `feat/r9-hardening` | `feat(platform): add resource tuning, autoscaling, hardening and rollout demo` |
| R10 | P33 | A / B | `ci/r10-final-pipelines` | `ci: finalise github actions and jenkins pipelines` |
| R11 | P34 | B / A | `docs/r11-submission` | `docs: add readme, decision records, report and submission checks` |

"Author" = the member whose machine runs Codex and `ship.sh` (their git identity authors the commits). Swap if it suits you, but keep it balanced: the contribution table must match git.

## 3. What is still manual in the whole plan

| When | What | Who |
|---|---|---|
| every run | `scripts/ship.sh --wait` (push) | author |
| every run | paste `REVIEW MODE ...` into Codex | partner |
| after R6 | check >= 60 fine-tuning examples; label the verdict set independently (about 1–2 h each); resolve disagreements together | both |
| after R6 | run the notebook on Colab/Kaggle, download the GGUF into `models/` (about 1–2 h wait) | either |
| R1 only, if asked | run the one `sudo` command Codex prints for Playwright system libraries | author |
| end | read/correct the report, take any STILL-MANUAL screenshots (GitHub pages), fill hours, sign the contribution table, submit on GCR | both |

---

## 4. Run prompts (paste exactly one at a time)

### R1 — Tooling bootstrap, Niche Analyst, AgenticOps core

~~~~
RUN R1. Read AGENTS.md fully (it is version 2: you automate everything except `git push`). Then execute this run end to end without asking questions unless a STOP condition applies.

BRANCH: feat/r1-analyst-agentops
PR TITLE: feat(analyst,agentops): add tooling, niche analyst, tracing, budgets, registry and replay
WORK PACKAGES: P16 "P16 Niche and trend analyst (M7)" [labels feat; milestone "Stage 3 Data and knowledge base"]; P17 "P17 AgenticOps core: traces, budgets, registry, replay (M13)" [labels feat; milestone "Stage 4 Agents and scoring"].

PART 0 — bootstrap (the tools do not exist yet, so do the first steps by hand):
1. Create and run `scripts/preflight.sh` (allow it to run on a non-main branch with `--allow-branch`): repo root; tree clean (EXCEPTION: the human has just copied the new `AGENTS.md` and `docs/work-packages/WORK_PACKAGES_*.md` into the repo, so those paths may be uncommitted; ignore them in this check and include them in the commit `docs: split work packages`); `git pull --ff-only` on main; docker works; minikube profile idea-validator running (start it if stopped) and kubectl context set; Ollama answers and has qwen2.5:3b-instruct and qwen2.5:7b-instruct; `.env` exists; `gh auth status` OK; warn if GH_PARTNER_USER / JENKINS_* are missing; disk free > 15 GB.
2. `git switch main && git pull --ff-only && git switch -c feat/r1-analyst-agentops`.
3. Create the tool scripts below (each with a `--help`, `set -euo pipefail`, shellcheck-clean if shellcheck is available, and tests under `tests/scripts/` using temporary git repos or stubs for `gh`). Commit them as one commit `ci: add run automation scripts (flow, guard, ship, evidence)`.
   - `scripts/guard_commit.sh`: inspects STAGED files (and with `--range <a..b>` every file changed in that range) and fails on: `.env`, `*.pem`, `*.key`, kubeconfig-like files, `*.gguf`, `.venv/`, `node_modules/`; any file over 5 MB unless it matches a line in `config/large_files_allowlist.txt` (create it with `data/snapshots/*` and `docs/screenshots/*`); secret patterns in added lines (`ghp_[A-Za-z0-9]{20,}`, `github_pat_[A-Za-z0-9_]{20,}`, `sk-[A-Za-z0-9]{20,}`, `AKIA[0-9A-Z]{16}`, `-----BEGIN [A-Z ]*PRIVATE KEY-----`, `JWT_SECRET=` or `PASSWORD=` followed by a real value in any file except `.env.example`). Tests must prove each rule blocks and clean input passes.
   - `scripts/flow.sh` with subcommands: `start <run> "<PR title>" <branch>` (preflight, switch to fresh main, create the branch if not yet on it, create `.flow/` with `run.json` and `progress.md`); `wp <WP> "<issue title>" "<labels,comma>" "<milestone>"` (create the GitHub issue with `gh issue create` assigned to @me, body = link to docs/work-packages/<WP>.md plus the first lines of its Acceptance section; record issue number in run.json; print the WP file path); `commit "<conventional message>" [--close <WP>]` (run the guard, `git add -A`, commit; with `--close` add a `Closes #<issue>` line to the body; append SHA and message to progress.md); `prbody` (build `.flow/pr-body.md` with sections Closes lines / What / Why / How tested / AI use / Screenshots from the report and run.json, and `.flow/pr.json` with title, labels (union of WP labels), milestone (of the first WP), closes[]); `status`. Add `.flow/` to .gitignore.
   - `scripts/ship.sh [--wait]` (human tool): refuse on main or a dirty tree; run `scripts/guard_commit.sh --range origin/main..HEAD`; `git push -u origin HEAD`; if no PR exists for the branch run `gh pr create --base main --head <branch> --title <from .flow/pr.json> --body-file .flow/pr-body.md --label ... --milestone ... --assignee @me --reviewer $GH_PARTNER_USER`; enable auto-merge with `gh pr merge <n> --auto --rebase`; print the PR URL and number. With `--wait`: poll `gh pr view` every 30 s printing one status line (checks, review decision, merge state) until MERGED (timeout 6 h) or CLOSED; if a required check fails print "CI FAILED: paste the FIX CI prompt into Codex" and exit 1; after merge `git switch main && git pull --ff-only` then run `scripts/wait_jenkins.sh`. It must be idempotent: running it again after fixes only pushes.
   - `scripts/wait_jenkins.sh`: read JENKINS_URL, JENKINS_USER, JENKINS_PASSWORD from `.env` (exit 2 with a clear "skipped" message if missing); find the Jenkins build of the job `idea-validator` for the current `origin/main` HEAD SHA (query `.../job/idea-validator/api/json?tree=builds[number,result,building,actions[lastBuiltRevision[SHA1]]]{0,15}`; verify the real JSON shape against the running Jenkins first); wait up to 10 minutes for it to start and finish; exit 0 on SUCCESS, 1 otherwise; print the build URL.
   - `scripts/evidence.sh <run> <name> -- <command...>`: runs the command, writes `docs/evidence/<run>/<name>.txt` with command, UTC timestamp, exit code and combined output (truncate at 400 lines keeping head and tail), returns the command's exit code.
   - `scripts/term_shot.py <evidence.txt> <out.png>`: renders the real captured text into a dark-theme monospace PNG with a header line (command, timestamp, exit code) using Pillow and an installed monospace font (find one with `fc-list`; fail clearly if none); wraps at 120 columns, max 60 lines (head and tail with "... N lines omitted ..."). Test it.
   - `scripts/shot.py <url> <out.png> [--wait-selector CSS] [--full-page] [--width 1280] [--login-url URL --user-selector CSS --password-selector CSS --submit-selector CSS --user U --password P]`: headless Chromium screenshot with Playwright. Install with `pip install playwright` (pin the version) and `playwright install chromium`; if system libraries are missing and a `sudo` command is needed, STOP with the exact command (STOP condition a), then continue with `resume`. Verify by screenshotting the Jenkins login page. Add `playwright` to a separate `requirements-tools.txt`.
   - `docs/screenshots/MANUAL_CHECKLIST.md`: list the screenshots that need a logged-in GitHub browser (protected main rule, PR with required checks, merge-conflict PR, green and failing GitHub Actions runs, Jenkins pages if not yet captured) with exact URL patterns and a column "done earlier? (human ticks)".
   - Add `GH_PARTNER_USER`, `JENKINS_URL`, `JENKINS_USER`, `JENKINS_PASSWORD` to `.env.example`.
4. Repo settings: try `gh api -X PATCH repos/{owner}/{repo} -F allow_auto_merge=true -F allow_rebase_merge=true -F delete_branch_on_merge=true` (keep squash merging enabled). If you are not allowed (403), STOP with the exact settings to tick (Settings -> General -> Pull Requests: "Allow auto-merge" and "Allow rebase merging"). Do NOT touch branch protection.
5. Split the files in docs/work-packages/ named WORK_PACKAGES_*.md into one file per work package `docs/work-packages/Pxx.md` (cut at each `## Pxx` heading, keep the heading and everything until the next `---` + heading). Verify that P16..P34 all exist. Commit as `docs: split work packages`.
6. From now on use `scripts/flow.sh`. Run `scripts/flow.sh start R1 "<PR title>" feat/r1-analyst-agentops` (it must be a no-op for the branch that already exists) and create both issues with `flow.sh wp` as listed above.

PART 1 — implement work packages P16 and P17 by their files `docs/work-packages/P16.md` and `P17.md` (TASKS, TESTS and ACCEPTANCE are binding; their routine text is superseded by AGENTS.md). Commit per phase with `flow.sh commit`, and the last commit of each WP with `--close`. Capture every acceptance command with `scripts/evidence.sh R1 <name> -- ...` and make the screenshots the WPs ask for (`scripts/term_shot.py`), saving captions in docs/screenshots/CAPTIONS.md.

PART 2 — finish: full `make lint type test`, `scripts/deploy.sh <tag>`, `scripts/smoke_test.sh`, `scripts/e2e_smoke.sh`, check pod memory with `kubectl top`, add AI-usage-log rows, `flow.sh prbody`, write the final report (AGENTS.md Section 6) to `.flow/report-R1.md`, commit any remaining files, print the report and `READY TO SHIP`. STOP.
~~~~

---

### R2 — Critic and Scorer

~~~~
RUN R2. Read AGENTS.md. Autonomous run, no questions unless a STOP condition applies.

BRANCH: feat/r2-critic-scorer
PR TITLE: feat(critic,scorer): add guardrails, claim checking, rubrics and scorer service
WORK PACKAGES: P18 "P18 Critic and guardrails (M12)" [labels feat; milestone "Stage 4 Agents and scoring"]; P19 "P19 Scorer service and rubrics (M10)" [labels feat; milestone "Stage 4 Agents and scoring"].

Steps: `scripts/flow.sh start R2 "<PR title>" feat/r2-critic-scorer`; for each WP `scripts/flow.sh wp ...` then implement docs/work-packages/<WP>.md (TASKS, TESTS, ACCEPTANCE binding), commit per phase (`flow.sh commit`, last commit of a WP with `--close <WP>`), capture acceptance evidence with `scripts/evidence.sh R2 <name> -- ...`, create the screenshots the WPs list. Update `config/registry.lock` for new prompts/rubrics and make `scripts/check_registry.py` pass. Then: `make lint type test`, `scripts/deploy.sh <tag>`, smoke and e2e scripts, `kubectl top`, AI-usage-log rows, `flow.sh prbody`, report to `.flow/report-R2.md`, print it and `READY TO SHIP`. STOP.
~~~~

---

### R3 — Validators and Validate workflow

~~~~
RUN R3. Read AGENTS.md. Autonomous run.

BRANCH: feat/r3-validators-orchestrator
PR TITLE: feat(validators,orchestrator): add features, four scorers and validate workflow
WORK PACKAGES: P20 "P20 Validators: features and four scorers (M9)" [labels feat; milestone "Stage 4 Agents and scoring"]; P21 "P21 Orchestrator validate workflow (M3)" [labels feat; milestone "Stage 5 Orchestration"].

Steps: as in R2 (`flow.sh start R3 ...`, `flow.sh wp` per WP, implement docs/work-packages/P20.md and P21.md, per-phase `flow.sh commit`, evidence with `scripts/evidence.sh R3 ...`). P21 includes real end-to-end validations on the cluster with real Ollama; they may take a long time, run them one at a time with `timeout` and report timings. Create the screenshots the WPs list (verdict-run, trace, insufficient-evidence). Finish exactly like R2 (lint, types, tests, deploy, smoke, e2e, AI log, prbody, report `.flow/report-R3.md`, `READY TO SHIP`). STOP.
~~~~

---

### R4 — Ideation, Discover, challenge, what-if, compare

~~~~
RUN R4. Read AGENTS.md. Autonomous run.

BRANCH: feat/r4-ideation-discover
PR TITLE: feat(ideation,orchestrator): add idea agents, discover workflow, challenge, what-if and compare
WORK PACKAGES: P22 "P22 Idea generator agents and Discover workflow (M8)" [labels feat; milestone "Stage 5 Orchestration"]; P23 "P23 Challenge, what-if, versions and compare" [labels feat; milestone "Stage 5 Orchestration"].

Steps: as in R2/R3 with run id R4 and docs/work-packages/P22.md, P23.md. Replace the P21 stubs for skeptic and suggest. P23 ends with `scripts/e2e_full.sh` on the cluster: keep its full output as evidence. Register new prompts in `config/registry.lock`. Finish like R2 (report `.flow/report-R4.md`, `READY TO SHIP`). STOP.
~~~~

---

### R5 — Full UI

~~~~
RUN R5. Read AGENTS.md. Autonomous run.

BRANCH: feat/r5-ui
PR TITLE: feat(ui): add full interface with live progress, verdict card, challenge and what-if
WORK PACKAGES: P24 "P24 UI shell, auth, profile, discover and live progress (M1)" [labels feat; milestone "Stage 6 UI"]; P25 "P25 UI validate flow, verdict card, challenge, what-if, history, compare" [labels feat; milestone "Stage 6 UI"].

Steps: as before with run id R5 and docs/work-packages/P24.md, P25.md. Install Playwright test dependencies for the UI e2e (reuse the browsers installed in R1; STOP only if a sudo command is needed). Run the Playwright e2e against the deployed cluster for real and capture the screenshots automatically into docs/screenshots with captions (profile, discover-live, discover-results, verdict-card, challenge, whatif-v2, insufficient-evidence, compare). Keep CI `ui-tests` Vitest-only and fast. Finish like R2 (report `.flow/report-R5.md`, `READY TO SHIP`). STOP.
~~~~

---

### R6 — Labelling tools, dataset pipeline, notebook, model serving (ends at a MANUAL GATE)

~~~~
RUN R6. Read AGENTS.md. Autonomous run that ends at a MANUAL GATE (Section 10).

BRANCH: feat/r6-finetune-pipeline
PR TITLE: feat(finetune): add labelling tools, dataset pipeline, training notebook and model serving
WORK PACKAGES: P26 "P26 Labelled evaluation set tooling" [labels test; milestone "Stage 7 Fine-tuning"]; P27 "P27 Fine-tuning dataset pipeline" [labels feat; milestone "Stage 7 Fine-tuning"]; P28 "P28 Training notebook and model evaluation script" [labels feat; milestone "Stage 7 Fine-tuning"]; P29 "P29 Fine-tuned model serving and fallback (M10)" [labels feat; milestone "Stage 7 Fine-tuning"].

Steps: as before with run id R6 and docs/work-packages/P26.md .. P29.md. P27 drafts >= 360 labelled examples with the 7B model on CPU: estimate the runtime first, run the job resumably in chunks, keep going until done. Do NOT fake hand-checking or human labels. Finalise dataset rules only in `--dry-run` mode. When all four WPs are implemented, tested, deployed (scorer works through fallback) and the PR text is ready, write the report and put the MANUAL GATE instructions from P27 (labelling, review, resolve, finalize, Colab training, GGUF into `models/`) at the top of the "Manual tasks" section with time estimates. Then print `READY TO SHIP` and STOP. The human will ship this PR first, do the manual gate, then start R7.
~~~~

---

### R7 — Evaluation, model comparison, verdict tuning (needs the manual gate done)

~~~~
RUN R7. Read AGENTS.md. Autonomous run.

BRANCH: feat/r7-eval-tuning
PR TITLE: feat(eval): add evaluation harness, model comparison and verdict tuning
WORK PACKAGES: P30 "P30 Evaluation harness and verdict tuning" [labels test; milestone "Stage 8 Evaluation and AgenticOps"].

First check the R6 manual gate outputs: `eval/labelled/final.jsonl` (>= 30 resolved ideas, >= 5 per class), `data/finetune/{train,val,test}.jsonl` finalized, and `models/scorer-lora-v1.gguf`. If the labelled set is missing STOP with instructions. If the dataset is finalized but the GGUF is missing, STOP and say how to get it. If both exist: run `scripts/finalize` checks, import the model (`scripts/import_model.sh`), switch `SCORER_BACKEND=finetuned`, run `jobs/finetune/evaluate.py` for the real base / fine-tuned / large comparison, then implement P30 (docs/work-packages/P30.md) including the eval Job, tuning with held-out validation, the baseline and `scripts/check_eval.sh`. Capture evidence and screenshots (confusion matrices, comparison table, retrieval table from eval/results). Finish like R2 (report `.flow/report-R7.md`, `READY TO SHIP`). STOP.
~~~~

---

### R8 — Drift, dashboard, behaviour tests

~~~~
RUN R8. Read AGENTS.md. Autonomous run.

BRANCH: feat/r8-drift-dashboard
PR TITLE: feat(agentops): add drift reports, dashboard and behaviour tests
WORK PACKAGES: P31 "P31 Drift reports, dashboard and behaviour tests" [labels feat,test; milestone "Stage 8 Evaluation and AgenticOps"].

Steps: as before with run id R8 and docs/work-packages/P31.md. Run a few real validations first so the dashboard has data. Capture the Grafana dashboard and the drift report screenshots automatically. Keep monitoring memory under 700 Mi. Finish like R2 (report `.flow/report-R8.md`, `READY TO SHIP`). STOP.
~~~~

---

### R9 — Resource tuning, autoscaling, hardening, rollout/rollback

~~~~
RUN R9. Read AGENTS.md. Autonomous run.

BRANCH: feat/r9-hardening
PR TITLE: feat(platform): add resource tuning, autoscaling, hardening and rollout demo
WORK PACKAGES: P32 "P32 Resource tuning, autoscaling, security and rollout demo" [labels platform; milestone "Stage 9 Platform hardening and submission"].

Steps: as before with run id R9 and docs/work-packages/P32.md. The rollout demo deliberately breaks and restores the gateway: make sure it ends healthy and report it. Never use `minikube delete`. Capture the rollout, rollback, NetworkPolicy and all-pods evidence as screenshots. Finish like R2 (report `.flow/report-R9.md`, `READY TO SHIP`). STOP.
~~~~

---

### R10 — Final CI/CD

~~~~
RUN R10. Read AGENTS.md. Autonomous run.

BRANCH: ci/r10-final-pipelines
PR TITLE: ci: finalise github actions and jenkins pipelines
WORK PACKAGES: P33 "P33 Final CI/CD pipelines" [labels ci; milestone "Stage 9 Platform hardening and submission"].

Steps: as before with run id R10 and docs/work-packages/P33.md. Keep the five required job ids unchanged. You may NOT change branch protection. Run each CI command locally and show results. After the PR merges, `scripts/wait_jenkins.sh` must show a green Jenkins build of the new main; if a nightly evaluation run is not due, trigger the Eval stage once via the Jenkins parameters (use the Jenkins API with the credentials in .env) and report. Finish like R2 (report `.flow/report-R10.md`, `READY TO SHIP`). STOP.
~~~~

---

### R11 — Documentation, report, submission pack

~~~~
RUN R11. Read AGENTS.md. Autonomous run.

BRANCH: docs/r11-submission
PR TITLE: docs: add readme, decision records, report and submission checks
WORK PACKAGES: P34 "P34 Documentation, report and submission pack" [labels docs; milestone "Stage 9 Platform hardening and submission"].

Steps: as before with run id R11 and docs/work-packages/P34.md. Every number in the report must come from `eval/results/*.json`, the agentops summaries or Prometheus via scripts, never typed by hand. Produce `docs/report/report.pdf` and report its page count (limit 10 pages excluding screenshots). Finish with `scripts/final_check.sh` and put its table in the report. In the "Manual tasks" section list exactly what remains for the humans (correct the report, STILL-MANUAL screenshots, hours, signatures, GCR upload). Report `.flow/report-R11.md`, `READY TO SHIP`. STOP.
~~~~

---

## 5. Helper prompts

**REVIEW MODE (your partner pastes this into THEIR Codex, in their clone of the repo):**
~~~~
REVIEW MODE: review PR #<number>. Follow AGENTS.md Section 7 "REVIEW MODE": `gh pr checkout`, read the diff against the spec and the work package files, run lint, types, tests and the acceptance commands that can run locally, look for secrets and scope creep, check that the issue/branch/commit conventions were followed. Approve only if everything passes and you are NOT the PR author; otherwise request changes with specifics. Do not edit code. Print a short review summary.
~~~~

**FIX CI (author pastes into Codex when GitHub Actions fails):**
~~~~
FIX CI. The PR for my current branch has failing checks. Read the failures with `gh pr checks` and `gh run view --log-failed`, fix the root cause (never weaken tests), run the same commands locally, commit with `scripts/flow.sh commit "fix(ci): <what>"`, update `.flow/pr-body.md` if needed, print a short report and `READY TO SHIP`. STOP.
~~~~

**FIX JENKINS (author pastes after `scripts/wait_jenkins.sh` reports a red build on main):**
~~~~
FIX JENKINS. The Jenkins build of the latest main failed. Read the console log through the Jenkins API (credentials in .env), reproduce locally with `scripts/ci_local.sh`, create a GitHub issue "Fix: <topic>" (label fix), a branch `fix/<topic>` from an up-to-date main, fix the cause, commit with `scripts/flow.sh commit`, build the PR text with `flow.sh prbody`, print a report and `READY TO SHIP`. STOP.
~~~~

**RESUME (after a crash, a STOP you resolved, or a context reset):**
~~~~
RESUME. Read AGENTS.md, `.flow/run.json` and `.flow/progress.md`, check `git status` and `git log`, then continue the current run from the first unfinished phase. Do not redo finished phases.
~~~~
