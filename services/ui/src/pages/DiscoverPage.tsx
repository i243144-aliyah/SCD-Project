/** Discover page — start a discover run and show ranked results. */

import { type FormEvent, useRef, useState } from "react";
import { api, getToken } from "../api";
import LiveProgress from "../components/LiveProgress";
import ApprovalModal from "../components/ApprovalModal";
import QuestionForm from "../components/QuestionForm";
import NavBar from "../components/NavBar";
import { useNavigate } from "../router";
import { initialProgress, reduceEvent } from "../eventReducer";
import type { ProgressState, RunEvent } from "../types";

export default function DiscoverPage() {
  const nav = useNavigate();
  const [notes, setNotes] = useState("");
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState<ProgressState>(initialProgress);
  const [results, setResults] = useState<Array<Record<string, unknown>>>([]);
  const [error, setError] = useState("");
  const controllerRef = useRef<AbortController | null>(null);

  async function startDiscover(e: FormEvent) {
    e.preventDefault();
    setRunning(true);
    setProgress(initialProgress);
    setResults([]);
    setError("");
    const controller = new AbortController();
    controllerRef.current = controller;

    try {
      const run = await api.post<{ run_id: string }>("/discover", {
        idea_text: notes,
      });
      const base = window.__CONFIG__?.API_BASE_URL?.replace(/\/+$/, "") ?? "";
      const token = getToken();
      const stream = await fetch(`${base}/runs/${encodeURIComponent(run.run_id)}/events`, {
        headers: { Authorization: `Bearer ${token}`, Accept: "text/event-stream" },
        signal: controller.signal,
      });
      if (!stream.ok || !stream.body) throw new Error("Could not connect to run events.");
      const reader = stream.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let currentProgress = initialProgress;
      const collected: Array<Record<string, unknown>> = [];
      try {
        while (true) {
          const { value, done: streamDone } = await reader.read();
          if (streamDone) break;
          buffer += decoder.decode(value, { stream: true });
          let end = buffer.indexOf("\n\n");
          while (end >= 0) {
            const lines = buffer.slice(0, end).split("\n");
            buffer = buffer.slice(end + 2);
            const name = lines.find((l) => l.startsWith("event: "))?.slice(7);
            const data = lines.find((l) => l.startsWith("data: "))?.slice(6);
            if (name && data) {
              const parsed = JSON.parse(data) as Record<string, unknown>;
              const eventData = (parsed["data"] as Record<string, unknown>) ?? parsed;
              const runEvent: RunEvent = { run_id: run.run_id, type: name, data: eventData };
              currentProgress = reduceEvent(currentProgress, runEvent);
              setProgress(currentProgress);

              if (name === "verdict" && eventData) {
                collected.push(eventData);
                setResults([...collected]);
              }
            }
            if (name === "done" || name === "error") {
              setResults([...collected]);
              return;
            }
            end = buffer.indexOf("\n\n");
          }
        }
      } finally {
        await reader.cancel().catch(() => {});
        reader.releaseLock();
      }
    } catch (err) {
      if (!controller.signal.aborted) {
        setError(err instanceof Error ? err.message : "Discover failed.");
      }
    } finally {
      if (!controller.signal.aborted) setRunning(false);
    }
  }

  async function handleApprove() {
    setProgress((p) => ({ ...p, approvalRequired: null }));
  }

  async function handleAnswer(answer: string) {
    setProgress((p) => ({ ...p, question: null }));
  }

  return (
    <main className="page">
      <NavBar />
      <h1>Discover Ideas</h1>
      <form onSubmit={startDiscover}>
        <label htmlFor="discover-notes">Notes (optional)</label>
        <textarea id="discover-notes" value={notes} onChange={(e) => setNotes(e.target.value)}
          rows={3} maxLength={2000} placeholder="Any specific interests or constraints..." />
        <button type="submit" disabled={running}>{running ? "Discovering..." : "Start Discovery"}</button>
      </form>
      {error && <p role="alert" className="error-message">{error}</p>}
      {running && <LiveProgress state={progress} />}

      {running && progress.question && (
        <QuestionForm question={progress.question} onSubmit={(a) => void handleAnswer(a)} />
      )}
      {running && progress.approvalRequired && (
        <ApprovalModal
          estimate={progress.approvalRequired.estimate}
          onApprove={() => void handleApprove()}
          onDecline={() => setProgress((p) => ({ ...p, approvalRequired: null }))}
        />
      )}

      {results.length > 0 && (
        <section>
          <h2>Ranked Ideas</h2>
          <ol className="discover-results">
            {results.map((r, i) => {
              const idea = r["idea"] as Record<string, unknown> | undefined;
              const title = String(idea?.["title"] ?? r["title"] ?? "Untitled");
              const verdictVal = String(
                (r["verdict"] as Record<string, unknown>)?.["verdict"] ?? r["verdict"] ?? "",
              );
              const score = Number(
                (r["verdict"] as Record<string, unknown>)?.["weighted_score"] ?? r["weighted_score"] ?? 0,
              );
              const reason = String(
                (r["verdict"] as Record<string, unknown>)?.["reason"] ?? r["reason"] ?? "",
              );
              const ideaId = String(r["idea_id"] ?? idea?.["idea_id"] ?? "");
              return (
                <li key={i} className="discover-result-item">
                  <div className="discover-result-header">
                    <strong>{title}</strong>
                    {verdictVal && (
                      <span className={`verdict-badge badge-${verdictVal.toLowerCase()}`}>
                        {verdictVal.replace(/_/g, " ")}
                      </span>
                    )}
                    {score > 0 && <small>{score.toFixed(1)}</small>}
                  </div>
                  {reason && <p className="discover-result-reason">{reason}</p>}
                  {ideaId && (
                    <button type="button" className="btn-sm"
                      onClick={() => nav(`/idea/${ideaId}`)}>
                      View verdict
                    </button>
                  )}
                </li>
              );
            })}
          </ol>
        </section>
      )}
    </main>
  );
}
