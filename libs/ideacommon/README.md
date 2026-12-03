# ideacommon

Install from the repository root with `pip install -e libs/ideacommon`. Regenerate the
shared contracts with `python scripts/export_schemas.py`.

FastAPI services can include `make_health_router(service_name, ready_checks)` and call
`install_error_handlers(app)` and `install_metrics(app)`. Readiness checks may be synchronous
or asynchronous and return a boolean.

Use `TraceClient` as an async context manager or flush it at the end of a run. It sends
a JSON array of trace records to `AGENTOPS_URL/trace`. Failed batches remain queued
for the next flush, subject to the 1,000-record buffer. Consumers can use `run_id` and
`step_id` to recognize repeated deliveries.

Use `LLMClient` as an async context manager so it closes its HTTP client and flushes owned
traces. Structured replies accept a Pydantic model class or a JSON Schema object.
`OPENAI_COMPAT_BASE_URL` includes the API prefix, such as `/v1`, when the server requires it.
Set `LLM_PROVIDER=replay` and `LLM_RECORD_DIR` for offline replay. To create recordings,
set `LLM_REPLAY_MODE=record` and select the source with `LLM_RECORD_PROVIDER`.
Each SHA-256 key names a JSONL file containing the recorded reply and token counts.
Prices in `config/pricing.yaml` are notional USD per 1,000 tokens.
