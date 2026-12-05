/** Login / Register page. */

import { type FormEvent, useState } from "react";
import { api, isAuthenticated, setToken } from "../api";
import { useNavigate } from "../router";

interface TokenResponse {
  access_token: string;
}

export default function LoginPage() {
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  if (isAuthenticated()) {
    nav("/validate");
    return null;
  }

  async function submit(e: FormEvent, mode: "login" | "register") {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      if (mode === "register") {
        await api.post("/auth/register", { email, password });
      }
      const res = await api.post<TokenResponse>("/auth/login", { email, password });
      setToken(res.access_token);
      nav("/validate");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="status-panel">
      <h1>Idea Validator</h1>
      <form onSubmit={(e) => void submit(e, "login")}>
        <label htmlFor="login-email">Email</label>
        <input id="login-email" type="email" autoComplete="username" required
          value={email} onChange={(e) => setEmail(e.target.value)} />
        <label htmlFor="login-password">Password</label>
        <input id="login-password" type="password" autoComplete="current-password" required
          minLength={10} maxLength={256} value={password}
          onChange={(e) => setPassword(e.target.value)} />
        <div className="auth-buttons">
          <button type="submit" disabled={loading}>Sign in</button>
          <button type="button" disabled={loading}
            onClick={(e) => void submit(e as unknown as FormEvent, "register")}>
            Create account
          </button>
        </div>
      </form>
      {error && <p role="alert" className="error-message">{error}</p>}
    </main>
  );
}
