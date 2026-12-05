# WORK PACKAGES P16–P25 (binding: TASKS, TESTS, ACCEPTANCE)

Copy this file to `docs/work-packages/WORK_PACKAGES_1_P16-P25.md` in the repo. R1 splits it into one file per work package (`docs/work-packages/P16.md` ...). Git, issue, PR and routine text is defined in AGENTS.md Sections 7–10 and the run prompts; ignore anything about it here. Evidence = `scripts/evidence.sh <run> <name> -- <command>`.

---

## P16 — Niche and Trend Analyst (M7)

**Read:** AGENTS.md (L17, Section 3), description M7 row, guide Section 2 (niches, niche_stats).

**Tasks**
1. Clustering job (callable by POST /refresh and a CronJob run after ingestion): read card embeddings (mean of chunk embeddings) from kb, KMeans for k in a configured range (default 12–24) choosing k by silhouette score, fixed random seed; store assignments in `kb.niches` and `cards.niche` / `niche_tags`. Niche name = top 3 TF-IDF terms of the cluster (deterministic). Optional LLM renaming OFF by default. Keep niche ids stable across refreshes when a new cluster centroid matches an old one (cosine > 0.9), otherwise create a new id.
2. Time series: monthly `launches` (launch-kind cards by published_at) and `mentions` (all chunks) per niche into `kb.niche_stats`. `trend_slope` = slope of linear regression over the last 6 months of normalised launches (document the formula in docs/niches.md). Labels: `rising` if slope > +0.05; `saturated` if card count is in the top quartile AND slope <= 0.0; else `flat`. All thresholds in config/niches.yaml.
3. Gaps: complaint chunks whose best-matching LAUNCH card similarity is below a threshold (default 0.55) are gap candidates; cluster them per niche; each gap = {gap_id, niche, summary (a quote), evidence_ids[], n_independent_sources, n_platforms, missing_feature_hint, strength}. Return only gaps with >= 2 evidence ids. Inspect 10 sample gaps and document the threshold choice in docs/niches.md.
4. API: GET /niches (size, slope, label, top terms), GET /niches/{id} (series, top cards), GET /gaps?niche=&limit=, POST /classify {text} -> best niche + similarity, POST /refresh. Redis cache TTL 1 h. K8s: Deployment + CronJob; measure memory.

**Tests:** clustering determinism with seed; slope and label rules on synthetic series incl. edge cases; gap detection on a synthetic corpus; API tests; refresh idempotency (stable ids).

**Acceptance (capture evidence):** refresh on the real data; niches table (name, size, slope, label); 5 gaps whose evidence ids all exist in kb (verify by SQL); pytest output; pods Ready.

---

## P17 — AgenticOps core (M13): traces, budgets, registry, replay

**Read:** guide Section 2.3 (trace record), Section 7 (AgenticOps), AGENTS.md L18–L20.

**Tasks**
1. Trace service: POST /trace (one record or a list, validated against TraceRecord) appends to `/data/traces/<run_id>.jsonl` (PVC `trace-data` 1Gi) and upserts `ops.traces_index(run_id, kind, status, cost_usd, tokens_in, tokens_out, latency_ms, started_at, finished_at)` (Alembic, schema `ops`, own version table). GET /runs/{id}/trace (ordered by step_id, with parent links), GET /runs?limit=&status=, GET /runs/{id}/summary (cost, tokens, per-agent latency, fallbacks, cache hits, errors).
2. Budgets: `ideacommon.budget.BudgetTracker` (Redis hash `budget:{run}`) with `charge(run_id, kind, amount)` and `check(run_id, kind, estimate) -> ALLOW | NEEDS_APPROVAL(reason, remaining)`; defaults from config/budgets.yaml (L20: tokens, pages, steps, cost). Wire it into the LLM client (tokens/cost) and into tool-layer (replace its local page counter if different). Over budget NEVER continues silently.
3. Registry: `prompts/` (agent prompt files with front-matter `name`, `version`) and `rubrics/`; `ideacommon.registry` computes sha256 per file and parses versions; `config/registry.lock` (JSON: kind, name, version, sha256); `scripts/check_registry.py` fails if a file's content changed but its version did not (compared with the lock) and refreshes the lock with `--update`. GET /registry. Add the check to the CI job `unit-tests` (and Makefile `make test`).
4. Replay: `ideacommon.replay` loads a stored trace and serves recorded tool and LLM outputs keyed by (agent, kind, sha256(canonical input)); LLM replay provider and a `ToolClient` consult it when env `REPLAY_RUN_ID` is set. agentops CLI `python -m src.replay <run_id> --check` verifies a trace is replayable (every tool/LLM record has input and output) and prints the plan. Full re-execution is wired into the orchestrator in P21.
5. Metrics: /metrics on agentops adds gauges/counters from the index (verdicts_total, run_cost_usd_total, run_latency_seconds histogram). Make sure the shared latency metric has an `agent` label (`agent_step_seconds{agent}`); add it to ideacommon if missing.
6. Verify the existing services (tool-layer, kb, scouts, gateway) send trace records through TraceClient; fix any that do not.

**Tests:** trace ingest/validation/ordering; index upsert; budget allow/needs-approval/exceeded; registry lock logic (changed content without version bump fails); replay keyed lookup and missing-key error; synthetic-run round trip.

**Acceptance (evidence):** post a synthetic 12-step run to the cluster and read it back via /runs/{id}/trace and /summary; `check_registry.py` passes; `--check` replay passes; pods Ready. Screenshot via terminal capture: `trace-summary` (the summary output).

---

## P18 — Critic and Guardrails (M12)

**Read:** description M12 row; guide Sections 3 (M12 /check), 5; AGENTS.md 4.11.

**Tasks**
1. POST /check {claims:[{claim_id, text, evidence_ids[], dimension?}]} -> per claim {supported, reason, checks{ids_exist, numbers_ok, overlap_ok, entailed}}. Order: (1) every evidence id exists via kb GET /evidence/{id} (else `unknown_evidence`); (2) deterministic: every number, percentage and year in the claim appears in the evidence text, every product name in the claim appears in the evidence, token overlap >= configured minimum; (3) only if 1–2 pass: LLM entailment with the agent model, schema {supported, reason}, evidence inside `<data>` delimiters, temperature 0. supported = all pass. If the LLM is unavailable the claim is NOT supported (`llm_unavailable`): fail closed. Cache by hash.
2. POST /guard/input {text, kind: idea|notes|answer} -> {allowed, reasons[], sanitized}: length limits (idea 10..5000 chars), control characters, injection patterns (share the pattern file used by tool-layer through ideacommon so there is ONE source), fail closed.
3. POST /guard/sanitize {text} (same engine as tool-layer) for any untrusted text; counts `injections_blocked_total`.
4. POST /objections/review {objections:[{objection_id, dimension, claim, evidence_ids, severity}]} -> accepted/discarded each with a reason, using the /check logic; returns `accepted_objections` ready for the verdict engine (L11).
5. POST /budget/estimate {run_id, action, estimate{tokens,pages,cost}} -> {needs_approval, remaining} using BudgetTracker.
6. Enable the gateway input rail (`GATEWAY_GUARD_ENABLED=true` in the k8s ConfigMap); fail closed; update the NetworkPolicy matrix if needed (gateway -> critic, critic -> kb, critic -> ollama).

**Tests:** attack corpus (>= 20 injection strings incl. instructions inside fetched text, role markers, "reveal your prompt") and >= 20 benign idea texts; claim cases: supported, wrong number, fabricated id, unrelated evidence; LLM via replay fixtures; fail-closed cases; gateway rail integration test.

**Acceptance (evidence):** pytest; run /check on 5 real claims from kb evidence (show 3 supported, 2 unsupported); show /guard/input blocking a poisoned idea through the gateway; blocked-injection metric increased.

---

## P19 — Scorer service (M10 v0) and rubrics

**Read:** guide Sections 2.2, 6.1, 10 (rubric file); description Sections 5.1, 5.3; AGENTS.md L2, L17.

**Tasks**
1. `rubrics/<dimension>.yaml` for all six dimensions in the exact format of guide Section 10: `dimension, version: 1, scale: 0-5, anchors` for EVERY level 0..5, `features`, `output_schema`, `examples` (>= 1 per level, 36 total; fictional but realistic ideas with evidence quotes and ids in the right format, marked `synthetic: true`). Extra outputs: competition rubric `duplicate {flag, product, similar_card_id}`; feasibility rubric `complexity_multiplier` (0.5..2.0); risk rubric `blockers[] {name, reason, evidence_ids}`. Register them in config/registry.lock.
2. `prompts/scorer_system.md` (versioned): the system message of guide 6.1 ("Score the idea on {dimension} using rubric {dimension}@v{n}. Reply with JSON only.").
3. scorer service POST /score {rubric_id, idea{title,text}, profile?, evidence[], features{}} -> DimensionScore (+extras per rubric). User message format: `IDEA: ... FEATURES: {...} EVIDENCE: [card_x#c0] quote ...` with each evidence wrapped as data. Backend chain from env `SCORER_BACKEND` (`finetuned|ollama_base|ollama_large`): primary -> one retry on invalid output -> fallback to large model; log and count each fallback (`fallbacks_total`). `finetuned` loads llama-cpp-python from `SCORER_MODEL_PATH` in P29; until then it reports `not_available` and the chain falls back (default backend now `ollama_base`).
4. Validation: output must match the JSON schema; evidence_ids must be a subset of the evidence provided (drop invalid ids and log); if no valid id remains return `abstained=true`, score null, confidence 0; clamp ranges; record `rubric_version` (`demand_pain@v1`) and `model`. Timeouts 120 s. Traces and cost accounting on every call.
5. /ready reports which backends are usable.

**Tests (replay fixtures, no model needed):** valid output; invalid JSON then retry succeeds; two failures then fallback; hallucinated evidence id dropped; abstain when none valid; extras schemas; registry lock matches. 

**Acceptance (evidence):** one REAL scoring call per rubric (6) with real kb evidence on Ollama; show the six JSON outputs and latencies; pytest; pods Ready.

---

## P20 — Validators (M9): computed features and four scorers

**Read:** AGENTS.md L2–L4, L17; description M9 row and Section 3.2.

**Tasks**
1. POST /features {idea, profile} -> computed features and per-dimension evidence candidates, all deterministic given the inputs: queries to kb /search (separate query sets per dimension: problem phrases for demand, product/competitor phrasing for competition, feature phrases for differentiation, risk terms for risk), analyst /classify for the niche, niche stats (slope, label), kb /neighbors for similar cards. Features: `n_sources`, `n_platforms` (L4 definitions), `complaint_count`, `trend_growth`, `niche_label`, `competitor_count` (neighbors above a similarity threshold in config), `max_similarity`, `competitor_strength` (from funding_usd/stage/mentions), `skill_overlap` (profile skills vs a lexicon config/skills_lexicon.yaml), `available_hours` (hours_per_week x weeks_available x team_size), `base_hours` (config/effort_table.yaml: feature type -> hours, e.g. auth 12, crud 10, payments 25, ml_model 40, scraping 20, realtime 30, mobile_app 60, admin_dashboard 15; features detected from the idea text by lexicon first, LLM list-extraction with schema only as fallback), `risk_keyword_hits` (config/risk_lexicon.yaml: personal data, health, children, payments, ToS-violating scraping, platform dependency).
2. POST /scorers/{demand|competition|feasibility|risk}/run {idea, profile, features, evidence} -> list of DimensionScore: demand -> demand_pain; competition -> competition and differentiation (+duplicate extras); feasibility -> feasibility and learning plus `estimated_hours = base_hours x complexity_multiplier`; risk -> risk plus `blockers`. Each scorer has its own rubric(s), its own retrieval queries/tools and its own output schema, calls scorer /score, and abstains when it has no valid evidence ids.
3. POST /gate_inputs {features, scores} -> {n_sources, n_platforms, estimated_hours, available_hours, blockers, duplicate} (L4/L5 definitions; n_sources counts only evidence actually cited by the scores).
4. All outbound calls through ideacommon HTTP client with timeouts; traces on every call; no direct internet.

**Tests (respx fakes for kb/analyst/scorer):** feature determinism (same input twice -> identical); effort table detection; skill overlap; each scorer's schema and abstain path; gate_inputs counts; a scorer failing does not crash the others.

**Acceptance (evidence):** run /features and all four scorers on 3 real ideas (a strong-gap idea, a clone of a famous product, an idea in an empty niche) on the cluster; show features JSON and scores; pytest; pods Ready.

---

## P21 — Orchestrator: Validate workflow (M3)

**Read:** description Section 3.2 and M3 row; guide Sections 3, 7; AGENTS.md L5–L7, L13, L18, L20, L21, L23.

**Tasks**
1. `state_machine.py` (PURE transition table, exhaustively tested) plus an asyncio executor. States: INTAKE, AWAITING_ANSWER, EVIDENCE, AWAITING_APPROVAL, FEATURES, SCORING, VERDICT, CHALLENGE, WHATIF, CARD, DONE, FAILED, CANCELLED. Persist run state to store after every transition; on startup resume in-flight runs.
2. INTAKE: critic /guard/input; deterministic extraction of [target_customer, core_features, platform, data_needed]; clarifying questions only per L21 (max 3) -> event `question`, status awaiting_answer, resume on POST /runs/{id}/answer.
3. EVIDENCE: kb search; if too little evidence and the on-demand scout is estimated within budget -> scouts POST /scout then kb POST /ingest (new internal endpoint running the ingestion library on a manifest synchronously for small volumes); if over budget -> approval flow: store an approval record, event `approval_required` with the estimate, status awaiting_approval, resume on POST /runs/{id}/approve (decline = continue without the expensive step).
4. FEATURES (validators /features), SCORING: four scorer calls in parallel (asyncio.gather) with per-call timeout 150 s, 2 retries with exponential back-off + jitter; a scorer that still fails => its dimensions are abstained with reason (the run continues); events `agent_started`, `tool_call`, `llm_call`, `cost_update`, `score`.
5. VERDICT: Redis cache lookup by the L13 key; on miss call verdict /verdict with gate_inputs; store the verdict and dimension scores; cache it. CHALLENGE: call ideation /skeptic (interface only; until P22 a stub returning no objections, marked `TODO(P22)`), critic /objections/review, engine again with accepted_objections. WHATIF: engine /whatif then ideation /suggest (stub until P22 returning template text). CARD: assemble the result (verdict JSON, evidence items resolved with url and source, objections, trace id, cost) and emit `done`.
6. Budgets: check BudgetTracker before each step; every state transition writes a `decision` trace record. Re-run only what changed (L23): store a per-step input hash in the run state; `POST /runs/{id}/rerun {reason}` re-executes only affected steps. Finish replay: with `REPLAY_RUN_ID` set the LLM client and ToolClient serve recorded outputs.
7. Timeouts and cancellation: POST /runs/{id}/cancel; stuck steps fail with a clear error event.

**Tests:** transition table exhaustive (every state x event); executor with fakes for: happy path, scorer timeout then retry, scorer permanent failure -> abstain, approval accept and decline, clarifying-question flow, cache hit, re-run-only-changed (profile hours changed -> only feasibility + engine), crash recovery, replay of a recorded run produces identical verdict.

**Acceptance (evidence):** on the cluster with real Ollama: validate 3 ideas end to end through the gateway (GO or PIVOT example, NO-GO example, INSUFFICIENT_EVIDENCE example from an empty niche); show the verdict cards (JSON), the run trace summary and timing; show a cache hit on the second identical request; show an approval flow. Screenshots via terminal capture: `verdict-run`, `trace`, `insufficient-evidence`.

---

## P22 — Idea Generator agents (M8) and the Discover workflow

**Read:** description Section 3.1 and M8 row; AGENTS.md L22; guide Section 12 (common mistakes).

**Tasks**
1. Versioned prompt files `prompts/ideator.md`, `gap_analyst.md`, `skeptic.md`, `reviser.md`, `suggester.md` (front matter name/version; untrusted text in `<data>` delimiters; register in the lock).
2. ideation service: POST /ideate {profile, niches[], gaps[], n, avoid_titles[]} -> ideas [{title, pitch, problem, target_user, core_features[], gap_ids[], evidence_ids[]}]; every idea MUST cite >= 1 existing gap id and its evidence ids (validate against analyst/kb; drop violators and count them). Anti-copy rule: if kb /neighbors finds a card with similarity >= 0.9 and the same customer, reject the idea as a renamed copy. POST /gap_enrich {idea} -> complaints and missing features with evidence ids. POST /skeptic {idea, scores?, evidence} -> objections [{objection_id, dimension, claim, evidence_ids, severity: minor|major|fatal}] (objections without evidence ids are dropped). POST /revise {idea, objections|change} -> revised idea text. POST /suggest {idea, candidates} -> human-readable change text per engine candidate (labels only; numbers stay from the engine).
3. Orchestrator Discover workflow (state machine, same persistence/budget/trace rules as Validate): PROFILE -> NICHES (analyst niches filtered by interests, prefer rising/flat over saturated, or the niche the student asked for; top 3) -> IDEATE -> GAP -> SKEPTIC -> CRITIC (objections review) -> DECIDE (drop rule L22) -> loop up to 3 rounds (revise survivors with accepted objections) -> SELECT (max 5 survivors by gap strength and profile fit) -> VALIDATE each survivor by invoking the Validate workflow (at most 2 in parallel) -> RANK (GO > PIVOT > NO-GO > INSUFFICIENT_EVIDENCE, then score) -> RESULT: ranked list, each with verdict and a one-line reason. Live events name the agent.
4. Replace the P21 stubs (skeptic, suggest) with the real calls.

**Tests:** every idea has existing gap ids; renamed-copy rejection; skeptic objections without evidence dropped; drop rule; loop cap (3 rounds); ranking order; two different profiles (e.g. solo 20 h vs team of 3 with 200 h) produce different rankings or verdicts for the same niche (use fixtures); state-machine exhaustive test for Discover.

**Acceptance (evidence):** on the cluster run Discover for the same niche with the two profiles above; show both ranked lists with verdicts; show at least one idea dropped by the Skeptic with its evidence-backed objection; timing and cost per run.

---

## P23 — Challenge, what-if, versions and compare

**Read:** description user stories U7–U10; guide Section 3 (public endpoints); AGENTS.md L10, L11, L23.

**Tasks**
1. POST /ideas/{id}/challenge {version, dimension, claim_id or claim_text}: orchestrator run kind `challenge`: critic /check on that claim against its evidence. Supported -> `defended` (no change, recorded). Unsupported -> remove the unsupported evidence ids from that dimension, confidence -0.1; if no evidence remains the dimension becomes abstained; re-run the engine; store a new verdict row linked by `parent_verdict_id` (`challenged: true`); return {outcome: defended|removed, verdict}. Record the rule in docs/decisions/00x-challenge-semantics.md.
2. POST /ideas/{id}/whatif {version, change_index}: take the engine's candidate -> ideation /revise applies it to the idea text -> new idea version n+1 with `change_note` -> Validate workflow with re-run-only-what-changed (idea text changed => all steps) -> real v(n+1) verdict computed by scorers + engine (not the projection). Return the run id; the final verdict carries `previous_version` and the delta in score.
3. GET /ideas (history with latest verdict), GET /ideas/{id}/versions, GET /compare?a=<idea>:<version>&b=<idea>:<version> -> six dimensions side by side with scores, confidence, evidence counts, verdicts and deltas.
4. INSUFFICIENT_EVIDENCE results include `missing` and a plain-language list of what evidence was lacking (U10); never a guess.
5. `scripts/e2e_full.sh`: register -> profile -> discover -> pick an idea -> validate an own idea -> challenge a claim -> what-if -> v2 -> compare v1/v2 -> history, asserting each step with exit codes; the human-readable summary is printed.

**Tests:** challenge defended and removed paths; abstain when all evidence removed; what-if creates version 2 with change_note and keeps v1 intact; compare table; ownership checks; e2e script against fakes in CI-friendly mode.

**Acceptance (evidence):** run `scripts/e2e_full.sh` on the cluster and keep the full output; show the v1 vs v2 compare JSON.

---

## P24 — UI part 1 (M1): shell, auth, profile, Discover, live progress

**Read:** description user stories U1–U4; guide Section 3; AGENTS.md 4.4 (runtime config), L18.

**Tasks**
1. React + Vite + TypeScript app with react-router. API base address read at RUNTIME from `/config.js` (never baked in). Pages: Login/Register, Profile (skills tags, hours/week, weeks, team size, compute, goal, interests; saved via PUT /profile; shows profile version), Discover (niche box + notes), Run page.
2. Token handling: JWT kept in memory with sessionStorage backup; all requests through one `api.ts` client with error-envelope handling and 401 redirect.
3. Live progress: SSE through `@microsoft/fetch-event-source` (verify the package and its API; native EventSource cannot send the Authorization header), reconnect with Last-Event-ID. A reducer turns events into: current agent, list of tool calls, spend (tokens, cost, budget bar), questions, approval requests. Components: `LiveProgress`, `ApprovalModal` (shows the estimate and Approve/Decline -> POST /runs/{id}/approve), `QuestionForm` (POST /runs/{id}/answer).
4. Discover results page: ranked list, each idea with verdict badge, score, one-line reason and a link to its verdict card (card UI arrives in P25; link target exists as a placeholder route).
5. Styling: clean, responsive, accessible (labels, focus, contrast); plain CSS modules or one CSS file; no heavy UI frameworks.

**Tests:** Vitest + Testing Library for the reducer (all event types), ApprovalModal, QuestionForm, profile form validation, api client error handling; `npm run build` passes; ui container still starts with runtime config.

**Acceptance (evidence):** deploy; Playwright script `services/ui/e2e/part1.spec.ts` (not part of CI) against the cluster: register -> profile -> Discover -> watch live progress -> results; keep the output. Automatic screenshots (`scripts/shot.py` or Playwright): `profile`, `discover-live`, `discover-results`.

---

## P25 — UI part 2: Validate flow, verdict card, challenge, what-if, history, compare

**Read:** description user stories U5–U10 and Section 5; AGENTS.md L10–L12.

**Tasks**
1. Validate page (title + idea text, character counter) -> run page reusing P24 live progress, clarifying questions inline.
2. VerdictCard component: verdict badge (GO/PIVOT/NO-GO/INSUFFICIENT_EVIDENCE) and stability (STABLE/BORDERLINE with "what flips it" from `sensitivity.flips`); gates table (pass/fail with reason: hours gap, blocker names, duplicate product, evidence counts); six dimension rows with score bar, confidence, weight, and evidence links (title, source, URL opening in a new tab, quotes); overall score and confidence; versions used (engine, rubrics, profile weights); cost and a link to the trace summary. INSUFFICIENT_EVIDENCE variant lists `missing` and what evidence was lacking and states that the system does not guess.
3. Actions on the card: **Challenge** button per dimension/claim (POST /ideas/{id}/challenge, shows defended or removed and the updated card), **What would make this GO?** (lists candidates with projected score; **Apply** -> POST /ideas/{id}/whatif -> live progress -> version 2 card with a delta badge), version selector.
4. History page (GET /ideas) and Compare page (pick two ideas/versions -> table of six dimensions side by side with deltas).
5. Component tests for every card variant (GO, PIVOT, NO-GO, INSUFFICIENT_EVIDENCE, BORDERLINE), gates table, challenge outcomes, what-if apply, compare table; keep `ui-tests` fast in CI (Vitest only).
6. Playwright e2e `services/ui/e2e/full.spec.ts` against the cluster: register, profile, validate own idea, see card, challenge, what-if to v2, compare, history, and an INSUFFICIENT_EVIDENCE idea. Run it for real.

**Acceptance (evidence):** e2e output; automatic screenshots saved to docs/screenshots with captions: `verdict-card`, `challenge`, `whatif-v2`, `insufficient-evidence`, `compare`; `npm test` and `npm run build` pass; deployed.
