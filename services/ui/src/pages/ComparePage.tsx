/** Compare page — pick two ideas/versions and show side-by-side. */

import { useEffect, useState } from "react";
import { api } from "../api";
import CompareTable from "../components/CompareTable";
import NavBar from "../components/NavBar";
import type { CompareResult, IdeaHistory, IdeaVersion } from "../types";

export default function ComparePage() {
  const [ideas, setIdeas] = useState<IdeaHistory[]>([]);
  const [aId, setAId] = useState("");
  const [aVer, setAVer] = useState("");
  const [bId, setBId] = useState("");
  const [bVer, setBVer] = useState("");
  const [aVersions, setAVersions] = useState<IdeaVersion[]>([]);
  const [bVersions, setBVersions] = useState<IdeaVersion[]>([]);
  const [result, setResult] = useState<CompareResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get<IdeaHistory[]>("/ideas").then(setIdeas).catch(() => {});
  }, []);

  useEffect(() => {
    if (aId) {
      api.get<IdeaVersion[]>(`/ideas/${encodeURIComponent(aId)}/versions`)
        .then((vs) => { setAVersions(vs); if (vs.length > 0) setAVer(String(vs[vs.length - 1].version)); })
        .catch(() => setAVersions([]));
    }
  }, [aId]);

  useEffect(() => {
    if (bId) {
      api.get<IdeaVersion[]>(`/ideas/${encodeURIComponent(bId)}/versions`)
        .then((vs) => { setBVersions(vs); if (vs.length > 0) setBVer(String(vs[vs.length - 1].version)); })
        .catch(() => setBVersions([]));
    }
  }, [bId]);

  async function compare() {
    if (!aId || !aVer || !bId || !bVer) return;
    setLoading(true);
    setError("");
    try {
      const data = await api.get<CompareResult>(
        `/compare?a=${encodeURIComponent(`${aId}:${aVer}`)}&b=${encodeURIComponent(`${bId}:${bVer}`)}`,
      );
      setResult(data);
    } catch {
      setError("Could not load comparison.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="page">
      <NavBar />
      <h1>Compare</h1>
      <div className="compare-picker">
        <div className="compare-side">
          <label htmlFor="compare-a-idea">Idea A</label>
          <select id="compare-a-idea" value={aId} onChange={(e) => setAId(e.target.value)}>
            <option value="">Select an idea...</option>
            {ideas.map((idea) => (
              <option key={idea.idea_id} value={idea.idea_id}>{idea.title}</option>
            ))}
          </select>
          {aVersions.length > 0 && (
            <>
              <label htmlFor="compare-a-ver">Version</label>
              <select id="compare-a-ver" value={aVer} onChange={(e) => setAVer(e.target.value)}>
                {aVersions.map((v) => (
                  <option key={v.version} value={v.version}>v{v.version} — {v.verdict}</option>
                ))}
              </select>
            </>
          )}
        </div>
        <div className="compare-side">
          <label htmlFor="compare-b-idea">Idea B</label>
          <select id="compare-b-idea" value={bId} onChange={(e) => setBId(e.target.value)}>
            <option value="">Select an idea...</option>
            {ideas.map((idea) => (
              <option key={idea.idea_id} value={idea.idea_id}>{idea.title}</option>
            ))}
          </select>
          {bVersions.length > 0 && (
            <>
              <label htmlFor="compare-b-ver">Version</label>
              <select id="compare-b-ver" value={bVer} onChange={(e) => setBVer(e.target.value)}>
                {bVersions.map((v) => (
                  <option key={v.version} value={v.version}>v{v.version} — {v.verdict}</option>
                ))}
              </select>
            </>
          )}
        </div>
      </div>
      <button type="button" onClick={() => void compare()}
        disabled={loading || !aId || !aVer || !bId || !bVer}>
        {loading ? "Loading..." : "Compare"}
      </button>
      {error && <p role="alert" className="error-message">{error}</p>}
      {result && <CompareTable data={result} />}
    </main>
  );
}
