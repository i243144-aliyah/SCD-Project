# M10 — Scoring Model

The scorer uses `SCORER_BACKEND=ollama_base` by default. To use the trained GGUF,
first deploy the scorer image and model PVC, then run:

```sh
scripts/import_model.sh models/scorer-lora-v1.gguf
scripts/set_scorer_backend.sh finetuned
kubectl --context idea-validator -n idea-validator exec deployment/scorer -- \
  python -c 'import json, urllib.request; print(json.load(urllib.request.urlopen("http://127.0.0.1:8000/ready")))'
```

The importer streams the model into the `models-pvc`, verifies its SHA-256 in a
Kubernetes Job, and records the source name and digest in `scorer-model-info`.
The scorer mounts the PVC read-only. Switch back to `ollama_base` or
`ollama_large` with the same backend script. A missing or unloadable GGUF leaves
the service ready and falls through to the configured Ollama models.

The CPU runtime is pinned to `llama-cpp-python==0.3.38`; its Python 3.12
manylinux CPU wheel was verified before adding it to the image. Model usage has
zero API-token cost; inference latency and pod memory are captured in
`docs/resources.md` after the first real model call.
