import { type FormEvent, useEffect, useRef, useState } from "react";

const starterProfile = {
  skills: [],
  hours_per_week: 10,
  weeks_available: 12,
  team_size: 1,
  compute: "laptop",
  goal: "portfolio",
  interests: [],
};

function apiBase() {
  return window.__CONFIG__?.API_BASE_URL?.replace(/\/+$/, "");
}

export default function ValidationForm() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [token, setToken] = useState("");
  const [needsProfile, setNeedsProfile] = useState(false);
  const [title, setTitle] = useState("");
  const [idea, setIdea] = useState("");
  const [running, setRunning] = useState(false);
  const [events, setEvents] = useState<string[]>([]);
  const [verdict, setVerdict] = useState<unknown>(null);
  const [error, setError] = useState("");
  const request = useRef<AbortController>(null);

  useEffect(() => () => request.current?.abort(), []);

  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const base = apiBase();
    if (!base) return setError("Gateway URL is unavailable.");
    const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement;
    const credentials = {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    };
    setError("");
    setRunning(true);
    try {
      if (submitter?.value === "register") {
        const registration = await fetch(`${base}/auth/register`, credentials);
        if (!registration.ok) throw new Error("Could not create your account.");
      }
      const response = await fetch(`${base}/auth/login`, credentials);
      if (!response.ok) throw new Error("Could not sign in.");
      const session: { access_token: string } = await response.json();
      const profile = await fetch(`${base}/profile`, {
        headers: { Authorization: `Bearer ${session.access_token}` },
      });
      if (!profile.ok && profile.status !== 404) throw new Error("Could not load your profile.");
      setNeedsProfile(profile.status === 404);
      setToken(session.access_token);
      setPassword("");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not sign in.");
    } finally {
      setRunning(false);
    }
  }

  async function saveStarterProfile() {
    const base = apiBase();
    setError("");
    setRunning(true);
    try {
      const response = await fetch(`${base}/profile`, {
        method: "PUT",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify(starterProfile),
      });
      if (!response.ok) throw new Error("Could not save your profile.");
      setNeedsProfile(false);
    } catch {
      setError("Could not save your profile.");
    } finally {
      setRunning(false);
    }
  }

  async function validate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const base = apiBase();
    if (!base) return setError("Gateway URL is unavailable.");
    setRunning(true);
    setEvents([]);
    setVerdict(null);
    setError("");
    const controller = new AbortController();
    request.current = controller;
    const auth = { Authorization: `Bearer ${token}` };

    try {
      const response = await fetch(`${base}/validate`, {
        method: "POST",
        headers: { ...auth, "Content-Type": "application/json" },
        body: JSON.stringify({ title, idea_text: idea }),
        signal: controller.signal,
      });
      if (response.status === 401) {
        setToken("");
        throw new Error("Your session expired. Sign in again.");
      }
      if (!response.ok) throw new Error("Validation could not start.");
      const run: { run_id: string } = await response.json();
      const stream = await fetch(`${base}/runs/${encodeURIComponent(run.run_id)}/events`, {
        headers: { ...auth, Accept: "text/event-stream" },
        signal: controller.signal,
      });
      if (!stream.ok || !stream.body) throw new Error("Run events could not be loaded.");
      const reader = stream.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      try {
        while (true) {
          const { value, done } = await reader.read();
          if (done) throw new Error("Run events ended before completion.");
          buffer += decoder.decode(value, { stream: true });
          let end = buffer.indexOf("\n\n");
          while (end >= 0) {
            const lines = buffer.slice(0, end).split("\n");
            buffer = buffer.slice(end + 2);
            const name = lines.find((line) => line.startsWith("event: "))?.slice(7);
            const data = lines.find((line) => line.startsWith("data: "))?.slice(6);
            if (name) setEvents((previous) => [...previous, name]);
            if (name === "verdict" && data) setVerdict(JSON.parse(data).data);
            if (name === "done") return;
            if (name === "error") throw new Error("Validation could not finish.");
            end = buffer.indexOf("\n\n");
          }
        }
      } finally {
        await reader.cancel().catch(() => {});
        reader.releaseLock();
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(failure instanceof Error ? failure.message : "Validation could not finish.");
      }
    } finally {
      if (!controller.signal.aborted) setRunning(false);
    }
  }

  return (
    <>
      {!token && (
        <form onSubmit={authenticate}>
          <label htmlFor="account-email">Email</label>
          <input id="account-email" type="email" autoComplete="username" required
            value={email} onChange={(event) => setEmail(event.target.value)} />
          <label htmlFor="account-password">Password</label>
          <input id="account-password" type="password" autoComplete="current-password" required
            minLength={10} maxLength={256} value={password}
            onChange={(event) => setPassword(event.target.value)} />
          <button type="submit" value="login" disabled={running}>Sign in</button>
          <button type="submit" value="register" disabled={running}>Create account</button>
        </form>
      )}
      {token && needsProfile && (
        <button type="button" onClick={() => void saveStarterProfile()} disabled={running}>
          Save starter profile
        </button>
      )}
      {token && !needsProfile && (
        <form onSubmit={validate}>
          <label htmlFor="idea-title">Title</label>
          <input id="idea-title" value={title} onChange={(event) => setTitle(event.target.value)}
            maxLength={200} required />
          <label htmlFor="idea-text">Your idea</label>
          <textarea id="idea-text" value={idea} onChange={(event) => setIdea(event.target.value)}
            maxLength={5000} rows={4} required />
          <button type="submit" disabled={running || !title.trim() || !idea.trim()}>Validate</button>
        </form>
      )}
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
