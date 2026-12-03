import { type FormEvent, useEffect, useRef, useState } from "react";

// TODO(P08/P10/P21): Replace the example profile with the user's saved profile.
const profile = {
  user_id: "demo",
  skills: ["python", "react"],
  hours_per_week: 10,
  weeks_available: 12,
  team_size: 2,
  compute: "laptop",
  goal: "portfolio",
  interests: [],
};

const eventNames = ["run_started", "verdict", "done", "error"] as const;

export default function ValidationForm() {
  const [idea, setIdea] = useState("");
  const [running, setRunning] = useState(false);
  const [events, setEvents] = useState<string[]>([]);
  const [verdict, setVerdict] = useState<unknown>(null);
  const [error, setError] = useState("");
  const request = useRef<AbortController>(null);
  const stream = useRef<EventSource>(null);

  useEffect(() => () => {
    request.current?.abort();
    stream.current?.close();
  }, []);

  function finish() {
    stream.current?.close();
    stream.current = null;
    setRunning(false);
  }

  async function validate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const baseUrl = window.__CONFIG__?.API_BASE_URL?.replace(/\/+$/, "");
    if (!baseUrl) {
      setError("Gateway URL is unavailable.");
      return;
    }

    setRunning(true);
    setEvents([]);
    setVerdict(null);
    setError("");
    const controller = new AbortController();
    request.current = controller;

    try {
      const response = await fetch(`${baseUrl}/validate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ idea_text: idea, profile }),
        signal: controller.signal,
      });
      if (!response.ok) throw new Error("Validation request failed");
      const run: { run_id: string } = await response.json();
      if (controller.signal.aborted) return;

      const events = new EventSource(`${baseUrl}/runs/${encodeURIComponent(run.run_id)}/events`);
      stream.current = events;
      for (const name of eventNames) {
        events.addEventListener(name, (event) => {
          setEvents((previous) => [...previous, name]);
          if (name === "verdict" && event instanceof MessageEvent) {
            try {
              setVerdict(JSON.parse(event.data).data);
            } catch {
              setError("The verdict could not be read.");
              finish();
            }
          }
          if (name === "error") setError("Validation could not finish.");
          if (name === "error" || name === "done") finish();
        });
      }
    } catch {
      if (!controller.signal.aborted) {
        setError("Validation could not start.");
        finish();
      }
    }
  }

  return (
    <>
      <form onSubmit={validate}>
        <label htmlFor="idea-text">Your idea</label>
        <textarea
          id="idea-text"
          value={idea}
          onChange={(event) => setIdea(event.target.value)}
          maxLength={5000}
          rows={4}
          required
        />
        <button type="submit" disabled={running || !idea.trim()}>Validate</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {events.length > 0 && (
        <section aria-labelledby="run-events">
          <h2 id="run-events">Run events</h2>
          <ol aria-live="polite">
            {events.map((event, index) => <li key={index}>{event}</li>)}
          </ol>
        </section>
      )}
      {verdict !== null && (
        <section aria-labelledby="run-verdict">
          <h2 id="run-verdict">Verdict</h2>
          <pre>{JSON.stringify(verdict, null, 2)}</pre>
        </section>
      )}
    </>
  );
}
