| Date | Tool | What you asked for | What you changed | Why |
| --- | --- | --- | --- | --- |
| 2026-12-03 | Codex CLI | Check and install the listed setup dependencies, preserving existing installs | Requested a toolchain inventory and preservation of existing installs. | Establish the prerequisites without replacing working tools. |
| 2026-12-03 | Codex CLI | Recheck Docker and kubectl after enabling WSL integration | Enabled WSL integration and supplied successful Docker and Ollama host output. | Verify the host checks that were blocked in the sandbox. |
| 2026-12-03 | Codex CLI | P00 bootstrap the repository skeleton and verify the toolchain | Committed the bootstrap as eef7d72. | Establish the repository structure and local tooling. |
| 2026-12-03 | Codex CLI | P01 implement and test the shared ideacommon package and verify Ollama structured output | Opened and merged PR #2 after partner review. | Share typed contracts and clients across services. |
| 2026-12-03 | Codex CLI | Diagnose the P01 Ollama smoke HTTP 500 and surface the server response | Supplied the Ollama smoke-test HTTP 500 traceback. | Make future failures diagnosable from the test output. |
| 2026-12-03 | Codex CLI | P02 create the local Docker Compose stack and backend service generator, then verify the stack and a disposable service | Opened and merged PR #3 after partner review. | Provide reproducible Compose infrastructure and service scaffolds. |
| 2026-12-03 | Codex CLI | P03 provision and verify the Calico cluster, image registry, database, cache, and host Ollama route | Opened and merged PR #4 after partner review. | Establish Kubernetes infrastructure and host Ollama access. |
| 2026-12-03 | Codex CLI | P04 build and deploy the walking skeleton, including backend readiness, the React UI and ingress smoke checks | Opened and merged PR #5 after partner review. | Verify the walking skeleton before adding business logic. |
| 2026-12-03 | Codex CLI | P05 connect gateway, orchestrator, Redis SSE, the worked-example verdict, AgentOps, and UI, then verify on Kubernetes | Opened and merged PR #6 after partner review and requested browser access for evidence. | Verify the end-to-end thin slice and capture its output. |
| 2026-12-03 | Codex CLI | P06 add and locally verify the pull-request checks and collaboration templates | Opened and merged PR #7 after partner review. | Require automated checks on future changes. |
| 2026-12-03 | Codex CLI | Diagnose PR 7 manifest checksum failures and add verified release-download fallback | Supplied the failing hosted check and pushed the retry fix as 8ff45af. | Recover verified validator downloads while retaining the pinned hashes. |
| 2026-12-04 | Codex CLI | Close out P00–P06 and capture available evidence | Authorized the closeout and repository updates. | Complete the collaboration records and retain verifiable evidence. |
| 2026-12-04 | Codex CLI | P07 configure Jenkins, main-only cluster deployment, smoke rollback, and the nightly evaluation stub | Configured the `idea-validator` Jenkins job to track `main`, added the GitHub credential in Jenkins, and ran the successful deployment and forced-failure rollback builds. | Verified that Jenkins could deploy merged code and restore the previous deployment when the smoke stage failed. |
| 2026-12-04 | Codex CLI | P08 implement the deterministic verdict engine and verify the portfolio example on minikube | (human to fill) | (human to fill) |
| 2026-12-04 | Codex CLI | P09 implement Store persistence, Alembic migrations, layered HTTP API, and Redis cache | (human to fill) | (human to fill) |
| 2026-12-04 | Codex CLI | P10 implement Gateway authentication, profile, authorized run endpoints, and Redis limits and SSE | (human to fill) | (human to fill) |
| 2026-12-04 | Codex CLI | P11 verify source APIs and implement controlled Tool Layer fetch, limits, cache, and sanitisation | (human to fill) | (human to fill) |
| 2026-12-04 | Codex CLI | P12 restrict Calico network paths and verify denial, allowed egress, and service health in minikube | (human to fill) | (human to fill) |
| 2026-12-04 | Codex CLI | P13 add scheduled and on-demand scouting, raw JSONL persistence, and Tool Layer-only collection | (human to fill) | (human to fill) |
| 2026-12-05 | Codex CLI | P14 KB schema, deterministic ingestion, offline embeddings, backfill and snapshot | (human to fill) | (human to fill) |
| 2026-12-06 | Copilot SDK | Added KB hybrid search/evidence validation and a resumable real-source P27 draft/finalization pipeline | Human review pending (no PR created yet) | Prevent synthetic or unevidenced records from entering training data and preserve resumability. |
| 2026-12-06 | Copilot SDK | Added scorer prompt v2 versioning and stale-prompt checks for dataset finalization and model evaluation | Human review pending (no PR created yet) | Make prompt changes traceable and ensure evaluation uses examples built from the same prompt version. |

Retrospective entries record observable repository actions and the conversation. They leave the attribution of any separate human code edits for the members to confirm.

| 2026-12-06 | Copilot SDK | Prepare the submission report and identify remaining project deliverables | Generated a formatted report draft, PDF/DOCX, architecture figure, screenshot checklist, and unsigned contribution-table draft; marked missing evidence explicitly. Human review pending; no PR created. | Keep the submission material traceable to real repository evidence and avoid inventing unfinished evaluation results. |
