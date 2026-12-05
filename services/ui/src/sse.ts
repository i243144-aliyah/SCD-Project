/** SSE helper using @microsoft/fetch-event-source for auth header support. */

import { fetchEventSource } from "@microsoft/fetch-event-source";
import { getToken } from "./api";
import type { ProgressState, RunEvent } from "./types";
import { initialProgress, reduceEvent } from "./eventReducer";

function apiBase(): string {
  return window.__CONFIG__?.API_BASE_URL?.replace(/\/+$/, "") ?? "";
}

export interface SSECallbacks {
  onProgress: (state: ProgressState) => void;
  onDone: (state: ProgressState) => void;
  onError: (message: string) => void;
}

export function connectToRun(
  runId: string,
  callbacks: SSECallbacks,
  signal?: AbortSignal,
): void {
  const base = apiBase();
  if (!base) {
    callbacks.onError("Gateway URL is unavailable.");
    return;
  }

  let state = initialProgress;

  void fetchEventSource(`${base}/runs/${encodeURIComponent(runId)}/events`, {
    headers: {
      Authorization: `Bearer ${getToken()}`,
      Accept: "text/event-stream",
    },
    signal,
    onmessage(msg) {
      const eventType = msg.event || "message";
      let data: Record<string, unknown> = {};
      if (msg.data) {
        try {
          const parsed = JSON.parse(msg.data) as Record<string, unknown>;
          data = (parsed["data"] as Record<string, unknown>) ?? parsed;
        } catch {
          data = {};
        }
      }
      const runEvent: RunEvent = { run_id: runId, type: eventType, data };
      state = reduceEvent(state, runEvent);
      callbacks.onProgress(state);

      if (eventType === "done" || eventType === "error") {
        callbacks.onDone(state);
      }
    },
    onerror(err) {
      callbacks.onError(err instanceof Error ? err.message : "Connection lost.");
      throw err;
    },
    openWhenHidden: true,
  });
}
