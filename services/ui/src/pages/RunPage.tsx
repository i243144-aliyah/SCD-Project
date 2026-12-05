/** Run page — shows live progress for a running validation/discover run. */

import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import LiveProgress from "../components/LiveProgress";
import ApprovalModal from "../components/ApprovalModal";
import QuestionForm from "../components/QuestionForm";
import VerdictCard from "../components/VerdictCard";
import NavBar from "../components/NavBar";
import { useNavigate } from "../router";
import { connectToRun } from "../sse";
import { initialProgress } from "../eventReducer";
import type { ProgressState } from "../types";

interface Props {
  runId: string;
}

export default function RunPage({ runId }: Props) {
  const nav = useNavigate();
  const [progress, setProgress] = useState<ProgressState>(initialProgress);
  const [connected, setConnected] = useState(false);
  const controllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    controllerRef.current = controller;
    setConnected(true);

    connectToRun(runId, {
      onProgress: (state) => setProgress(state),
      onDone: (state) => {
        setProgress(state);
        setConnected(false);
      },
      onError: (message) => {
        setProgress((prev) => ({ ...prev, error: message, done: true }));
        setConnected(false);
      },
    }, controller.signal);

    return () => controller.abort();
  }, [runId]);

  async function handleApprove() {
    try {
      await api.post(`/runs/${encodeURIComponent(runId)}/approve`, { approved: true });
      setProgress((prev) => ({ ...prev, approvalRequired: null }));
    } catch { /* approval failed — user sees stale state */ }
  }

  function handleDecline() {
    void api.post(`/runs/${encodeURIComponent(runId)}/approve`, { approved: false });
    setProgress((prev) => ({ ...prev, approvalRequired: null }));
  }

  async function handleAnswer(answer: string) {
    try {
      await api.post(`/runs/${encodeURIComponent(runId)}/answer`, { answer });
      setProgress((prev) => ({ ...prev, question: null }));
    } catch { /* answer failed */ }
  }

  return (
    <main className="page">
      <NavBar />
      <h1>Run {runId.slice(0, 8)}...</h1>

      <LiveProgress state={progress} />

      {progress.question && (
        <QuestionForm question={progress.question} onSubmit={(a) => void handleAnswer(a)} />
      )}

      {progress.approvalRequired && (
        <ApprovalModal
          estimate={progress.approvalRequired.estimate}
          onApprove={() => void handleApprove()}
          onDecline={handleDecline}
        />
      )}

      {progress.verdictData && progress.done && (
        <VerdictCard
          verdict={progress.verdictData}
          onChallenge={progress.verdictData.idea_id
            ? () => nav(`/idea/${progress.verdictData!.idea_id}`)
            : undefined}
          onWhatIf={progress.verdictData.idea_id
            ? () => nav(`/idea/${progress.verdictData!.idea_id}`)
            : undefined}
        />
      )}

      {progress.done && progress.verdictData?.idea_id && (
        <button type="button" className="btn-primary"
          onClick={() => nav(`/idea/${progress.verdictData!.idea_id}`)}>
          View full verdict
        </button>
      )}

      {!connected && progress.done && !progress.verdictData && !progress.error && (
        <p>Run completed without a verdict.</p>
      )}
    </main>
  );
}
