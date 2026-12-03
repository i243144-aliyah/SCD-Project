import { useEffect, useState } from "react";
import ValidationForm from "./ValidationForm";

declare global {
  interface Window {
    __CONFIG__?: { API_BASE_URL?: string };
  }
}

type GatewayStatus = "checking" | "ready" | "unavailable";

const statusText: Record<GatewayStatus, string> = {
  checking: "Checking gateway…",
  ready: "Gateway ready",
  unavailable: "Gateway unavailable",
};

export default function App() {
  const [status, setStatus] = useState<GatewayStatus>("checking");

  useEffect(() => {
    const baseUrl = window.__CONFIG__?.API_BASE_URL;
    if (!baseUrl) {
      setStatus("unavailable");
      return;
    }

    const request = new AbortController();
    async function checkReady(url: string) {
      try {
        const response = await fetch(url, { signal: request.signal });
        const result: { status?: string } = response.ok ? await response.json() : {};
        if (!request.signal.aborted) {
          setStatus(result.status === "ready" ? "ready" : "unavailable");
        }
      } catch {
        if (!request.signal.aborted) setStatus("unavailable");
      }
    }

    void checkReady(`${baseUrl.replace(/\/+$/, "")}/ready`);
    return () => request.abort();
  }, []);

  return (
    <main className="status-panel">
      <h1>Idea Validator</h1>
      <p role="status" className="gateway-status" data-state={status}>
        <span aria-hidden="true" className="status-indicator" />
        {statusText[status]}
      </p>
      <ValidationForm />
    </main>
  );
}
