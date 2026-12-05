/** Validate page — submit an idea for validation. */

import { type FormEvent, useState } from "react";
import { api } from "../api";
import { useNavigate } from "../router";
import NavBar from "../components/NavBar";

export default function ValidatePage() {
  const nav = useNavigate();
  const [title, setTitle] = useState("");
  const [idea, setIdea] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const res = await api.post<{ run_id: string }>("/validate", {
        title,
        idea_text: idea,
      });
      nav(`/run/${res.run_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start validation.");
      setLoading(false);
    }
  }

  const charCount = idea.length;

  return (
    <main className="page">
      <NavBar />
      <h1>Validate an Idea</h1>
      <form onSubmit={submit}>
        <label htmlFor="val-title">Title</label>
        <input id="val-title" type="text" value={title}
          onChange={(e) => setTitle(e.target.value)}
          maxLength={200} required placeholder="A short title for your idea" />

        <label htmlFor="val-idea">Describe your idea</label>
        <textarea id="val-idea" value={idea}
          onChange={(e) => setIdea(e.target.value)}
          maxLength={5000} rows={6} required
          placeholder="Explain the problem, your proposed solution, target audience..." />
        <small className="char-counter">{charCount} / 5000</small>

        <button type="submit" disabled={loading || !title.trim() || !idea.trim()}>
          {loading ? "Starting..." : "Validate"}
        </button>
      </form>
      {error && <p role="alert" className="error-message">{error}</p>}
    </main>
  );
}
