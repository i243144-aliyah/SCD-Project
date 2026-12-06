"""Labelling UI — local FastAPI web app for labelling evaluation candidates (P26).

Usage:
    python -m jobs.evaluation.label_ui --labeller alice
    python -m jobs.evaluation.label_ui --labeller alice --review-examples
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

REPO_ROOT = Path(__file__).resolve().parents[2]
CANDIDATES_PATH = REPO_ROOT / "eval" / "labelled" / "candidates.jsonl"
DRAFTS_PATH = REPO_ROOT / "data" / "finetune" / "drafts_real.jsonl"


def labels_path(labeller: str) -> Path:
    return REPO_ROOT / "eval" / "labelled" / f"labels_{labeller}.jsonl"


def examples_path(labeller: str) -> Path:
    return REPO_ROOT / "data" / "finetune" / f"checked_{labeller}.jsonl"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    items = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def load_candidates() -> list[dict[str, Any]]:
    return load_jsonl(CANDIDATES_PATH)


def load_examples(path: Path = DRAFTS_PATH) -> list[dict[str, Any]]:
    return load_jsonl(path)


class LabelInput(BaseModel):
    item_id: str
    label: str
    note: str = ""
    score: float | None = None
    confidence: float | None = None


def create_app(
    labeller: str,
    review_mode: bool = False,
    drafts_path: Path = DRAFTS_PATH,
) -> FastAPI:
    app = FastAPI(title="Idea Validator Labelling UI")

    if review_mode:
        items = load_examples(drafts_path)
        output_path = examples_path(labeller)
        mode_name = "review-examples"
    else:
        items = load_candidates()
        output_path = labels_path(labeller)
        mode_name = "labelling"

    item_ids = {str(item["id"]) for item in items}
    done_ids = {
        str(record["id"]) for record in load_jsonl(output_path)
        if str(record["id"]) in item_ids
    }

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "mode": mode_name, "labeller": labeller}

    @app.get("/api/items")
    def get_items() -> dict[str, Any]:
        pending = [i for i in items if i["id"] not in done_ids]
        return {
            "total": len(items),
            "done": len(done_ids),
            "pending": len(pending),
            "next": pending[0] if pending else None,
        }

    @app.post("/api/label")
    def save_label(inp: LabelInput) -> dict[str, str]:
        if inp.item_id in done_ids:
            raise HTTPException(409, "Already labelled")
        item = next((i for i in items if i["id"] == inp.item_id), None)
        if not item:
            raise HTTPException(404, "Item not found")

        record: dict[str, Any] = {
            "id": inp.item_id,
            "labeller": labeller,
        }
        if review_mode:
            record["checked"] = True
            record["checker"] = labeller
            if inp.label == "accept":
                record["action"] = "accept"
            elif inp.label == "reject":
                record["action"] = "reject"
            else:
                record["action"] = "edit"
                if inp.score is not None:
                    record["score"] = inp.score
                if inp.confidence is not None:
                    record["confidence"] = inp.confidence
        else:
            record["label"] = inp.label

        if inp.note:
            record["note"] = inp.note

        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("a") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        done_ids.add(inp.item_id)
        return {"status": "saved", "id": inp.item_id}

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Labelling UI ({mode_name})</title>
<style>
  body {{ font-family: system-ui; max-width: 48rem; margin: 2rem auto; padding: 0 1rem; }}
  .card {{ border: 1px solid #ccc; border-radius: 0.5rem; padding: 1.5rem; margin: 1rem 0; }}
  .btn {{ padding: 0.5rem 1rem; border: none; border-radius: 0.375rem; cursor: pointer; font-size: 1rem; margin: 0.25rem; }}
  .btn-go {{ background: #d4edda; color: #145942; }} .btn-pivot {{ background: #fff3cd; color: #856404; }}
  .btn-nogo {{ background: #f8d7da; color: #721c24; }} .btn-ie {{ background: #e0e8f0; color: #364b60; }}
  .btn-accept {{ background: #d4edda; color: #145942; }} .btn-reject {{ background: #f8d7da; color: #721c24; }}
  .btn-edit {{ background: #fff3cd; color: #856404; }}
  .progress {{ color: #666; }} textarea {{ width: 100%; padding: 0.5rem; }}
  .edit-fields {{ margin: 0.5rem 0; }} .edit-fields input {{ width: 4rem; }}
</style>
</head>
<body>
  <h1>Labelling: {mode_name}</h1>
  <p>Labeller: <strong>{labeller}</strong></p>
  <p class="progress" id="progress">Loading...</p>
  <div id="item-card" class="card" style="display:none;">
    <h2 id="item-title"></h2>
    <p id="item-text"></p>
    <div id="item-profile"></div>
    <div id="item-evidence"></div>
    <hr>
    <textarea id="note" rows="2" placeholder="Optional note..."></textarea>
    <div id="edit-fields" class="edit-fields" style="display:none;">
      <label>Score: <input type="number" id="edit-score" min="0" max="5" step="0.5"></label>
      <label>Confidence: <input type="number" id="edit-confidence" min="0" max="1" step="0.1"></label>
    </div>
    <div id="buttons"></div>
  </div>
  <div id="done-msg" style="display:none;"><h2>All items labelled!</h2></div>
  <script>
    let currentItem = null;
    const reviewMode = {'true' if review_mode else 'false'};

    async function loadNext() {{
      const res = await fetch('/api/items');
      const data = await res.json();
      document.getElementById('progress').textContent = `${{data.done}} / ${{data.total}} done (${{data.pending}} remaining)`;
      if (!data.next) {{
        document.getElementById('item-card').style.display = 'none';
        document.getElementById('done-msg').style.display = 'block';
        return;
      }}
      currentItem = data.next;
      document.getElementById('item-card').style.display = 'block';
      document.getElementById('done-msg').style.display = 'none';
      document.getElementById('item-title').textContent = currentItem.title || currentItem.id;
      document.getElementById('item-text').textContent = currentItem.idea_text || currentItem.idea || '';
      const profile = currentItem.profile;
      document.getElementById('item-profile').innerHTML = profile
        ? `<small>Profile: ${{profile.goal || ''}} | ${{profile.hours_per_week || '?'}}h/wk | team ${{profile.team_size || 1}}</small>` : '';
      const evidenceContainer = document.getElementById('item-evidence');
      evidenceContainer.replaceChildren();
      const evidenceHeading = document.createElement('h3');
      evidenceHeading.textContent = 'Retrieved evidence';
      evidenceContainer.appendChild(evidenceHeading);
      for (const evidence of currentItem.evidence || []) {{
        const row = document.createElement('div');
        const citation = document.createElement('strong');
        citation.textContent = `${{evidence.source || 'source'}} · ${{evidence.id || ''}}`;
        const text = document.createElement('p');
        text.textContent = evidence.text || '';
        const url = document.createElement('small');
        url.textContent = evidence.url || '';
        row.append(citation, text, url);
        evidenceContainer.appendChild(row);
      }}
      const rubric = currentItem.rubric || {{}};
      const rubricBlock = document.createElement('pre');
      rubricBlock.textContent = JSON.stringify(rubric.anchors || {{}}, null, 2);
      evidenceContainer.appendChild(rubricBlock);
      const draft = document.createElement('p');
      draft.textContent = `Draft score: ${{currentItem.score}} / 5; confidence: ${{currentItem.confidence}}. ${{currentItem.reason || ''}}`;
      evidenceContainer.appendChild(draft);
      document.getElementById('note').value = '';

      const btns = document.getElementById('buttons');
      btns.innerHTML = '';
      if (reviewMode) {{
        btns.innerHTML = '<button class="btn btn-accept" onclick="submitLabel(\\'accept\\')">Accept</button>' +
          '<button class="btn btn-edit" onclick="showEdit()">Edit</button>' +
          '<button class="btn btn-reject" onclick="submitLabel(\\'reject\\')">Reject</button>';
      }} else {{
        btns.innerHTML = '<button class="btn btn-go" onclick="submitLabel(\\'GO\\')">GO</button>' +
          '<button class="btn btn-pivot" onclick="submitLabel(\\'PIVOT\\')">PIVOT</button>' +
          '<button class="btn btn-nogo" onclick="submitLabel(\\'NO-GO\\')">NO-GO</button>' +
          '<button class="btn btn-ie" onclick="submitLabel(\\'INSUFFICIENT_EVIDENCE\\')">INSUFF. EVIDENCE</button>';
      }}
    }}

    function showEdit() {{
      document.getElementById('edit-fields').style.display = 'block';
    }}

    async function submitLabel(label) {{
      const body = {{ item_id: currentItem.id, label: label, note: document.getElementById('note').value }};
      const scoreEl = document.getElementById('edit-score');
      const confEl = document.getElementById('edit-confidence');
      if (scoreEl.value) body.score = parseFloat(scoreEl.value);
      if (confEl.value) body.confidence = parseFloat(confEl.value);
      await fetch('/api/label', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json' }}, body: JSON.stringify(body) }});
      document.getElementById('edit-fields').style.display = 'none';
      scoreEl.value = ''; confEl.value = '';
      loadNext();
    }}

    loadNext();
  </script>
</body></html>"""

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Labelling UI")
    parser.add_argument("--labeller", required=True, help="Your name (used for label file)")
    parser.add_argument("--review-examples", action="store_true", help="Review fine-tuning examples mode")
    parser.add_argument(
        "--drafts",
        type=Path,
        default=DRAFTS_PATH,
        help="Draft JSONL file to review (default: real P27 drafts)",
    )
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    app = create_app(
        args.labeller,
        review_mode=args.review_examples,
        drafts_path=args.drafts.resolve(),
    )
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
