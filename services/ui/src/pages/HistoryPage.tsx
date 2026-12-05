/** History page — list all ideas with their latest verdicts. */

import { useEffect, useState } from "react";
import { api } from "../api";
import { useNavigate } from "../router";
import NavBar from "../components/NavBar";
import type { IdeaHistory } from "../types";

export default function HistoryPage() {
  const nav = useNavigate();
  const [ideas, setIdeas] = useState<IdeaHistory[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get<IdeaHistory[]>("/ideas")
      .then(setIdeas)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  return (
    <main className="page">
      <NavBar />
      <h1>History</h1>
      {loading && <p>Loading...</p>}
      {!loading && ideas.length === 0 && <p>No ideas validated yet.</p>}
      {ideas.length > 0 && (
        <ul className="idea-list">
          {ideas.map((idea) => (
            <li key={idea.idea_id}>
              <button type="button" className="idea-link" onClick={() => nav(`/idea/${idea.idea_id}`)}>
                <strong>{idea.title}</strong>
                <span className={`verdict-badge badge-${idea.latest_verdict.toLowerCase().replace(/-/g, "_")}`}>
                  {idea.latest_verdict.replace(/_/g, " ")}
                </span>
                <small>v{idea.latest_version}</small>
              </button>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
