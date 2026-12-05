/** Idea page — shows the verdict card with challenge, what-if, and version selector. */

import { useEffect, useState } from "react";
import { api } from "../api";
import NavBar from "../components/NavBar";
import VerdictCard from "../components/VerdictCard";
import WhatIfPanel from "../components/WhatIfPanel";
import { useNavigate } from "../router";
import type { CompareResult, DimensionScore, EvidenceLink, IdeaVersion, Verdict } from "../types";

const DIMENSIONS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"];

interface Props {
  ideaId: string;
}

export default function IdeaPage({ ideaId }: Props) {
  const nav = useNavigate();
  const [versions, setVersions] = useState<IdeaVersion[]>([]);
  const [selectedVersion, setSelectedVersion] = useState<number | null>(null);
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [challenging, setChallenging] = useState(false);
  const [showWhatIf, setShowWhatIf] = useState(false);

  useEffect(() => {
    setLoading(true);
    void loadVersions();
  }, [ideaId]);

  useEffect(() => {
    if (selectedVersion != null) void loadVerdict(selectedVersion);
  }, [ideaId, selectedVersion]);

  async function loadVersions() {
    try {
      const vs = await api.get<IdeaVersion[]>(`/ideas/${encodeURIComponent(ideaId)}/versions`);
      setVersions(vs);
      if (vs.length > 0) {
        setSelectedVersion(vs[vs.length - 1].version);
      }
    } catch {
      setError("Could not load idea versions.");
      setLoading(false);
    }
  }

  async function loadVerdict(version: number) {
    setLoading(true);
    setError("");
    try {
      const ref = `${ideaId}:${version}`;
      const result = await api.get<CompareResult>(
        `/compare?a=${encodeURIComponent(ref)}&b=${encodeURIComponent(ref)}`,
      );
      const side = result.a;
      const scores: DimensionScore[] = [];
      for (const dim of DIMENSIONS) {
        const d = side.dimensions[dim];
        if (!d) continue;
        scores.push({
          dimension: dim,
          score: Number(d["score"] ?? 0),
          confidence: Number(d["confidence"] ?? 0),
          weight: Number(d["weight"] ?? 0),
          evidence_ids: (d["evidence_ids"] as string[] | undefined) ?? [],
          evidence: (d["evidence"] as EvidenceLink[] | undefined) ?? undefined,
          reason: String(d["reason"] ?? ""),
          abstained: Boolean(d["abstained"]),
          extras: {},
        });
      }

      setVerdict({
        run_id: "",
        idea_id: ideaId,
        version,
        verdict: side.verdict as Verdict["verdict"],
        stability: "STABLE",
        weighted_score: side.weighted_score,
        confidence: 0,
        scores,
        gates: [],
        sensitivity: { flips: [] },
        versions: { engine: "", rubrics: "", profile_weights: "" },
        cost_usd: 0,
        trace_id: "",
      });
    } catch {
      setError("Could not load verdict for this version.");
    } finally {
      setLoading(false);
    }
  }

  async function handleChallenge(dimension: string) {
    setChallenging(true);
    try {
      const result = await api.post<{ verdict?: Verdict }>(`/ideas/${encodeURIComponent(ideaId)}/challenge`, {
        dimension,
        version: selectedVersion,
      });
      if (result.verdict) {
        setVerdict(result.verdict);
        await loadVersions();
      }
    } catch {
      setError("Challenge failed.");
    } finally {
      setChallenging(false);
    }
  }

  async function handleWhatIfApply(dimension: string, delta: number) {
    try {
      const result = await api.post<{ run_id?: string; verdict?: Verdict }>(
        `/ideas/${encodeURIComponent(ideaId)}/whatif`,
        { dimension, delta, version: selectedVersion },
      );
      if (result.run_id) {
        nav(`/run/${result.run_id}`);
      } else if (result.verdict) {
        setVerdict(result.verdict);
        await loadVersions();
        setShowWhatIf(false);
      }
    } catch {
      setError("What-if analysis failed.");
    }
  }

  return (
    <main className="page">
      <NavBar />
      <h1>Idea Details</h1>

      {versions.length > 1 && (
        <div className="version-selector">
          <label htmlFor="version-select">Version:</label>
          <select id="version-select" value={selectedVersion ?? ""}
            onChange={(e) => setSelectedVersion(Number(e.target.value))}>
            {versions.map((v) => (
              <option key={v.version} value={v.version}>
                v{v.version} — {v.verdict} ({v.weighted_score.toFixed(1)})
              </option>
            ))}
          </select>
        </div>
      )}

      {loading && <p>Loading...</p>}
      {error && <p role="alert" className="error-message">{error}</p>}

      {verdict && !loading && (
        <>
          <VerdictCard
            verdict={verdict}
            onChallenge={challenging ? undefined : (dim) => void handleChallenge(dim)}
            onWhatIf={() => setShowWhatIf(!showWhatIf)}
          />

          {showWhatIf && verdict.what_if_candidates && verdict.what_if_candidates.length > 0 && (
            <WhatIfPanel
              candidates={verdict.what_if_candidates}
              onApply={(dim, delta) => void handleWhatIfApply(dim, delta)}
            />
          )}

          {showWhatIf && (!verdict.what_if_candidates || verdict.what_if_candidates.length === 0) && (
            <p className="info-message">No what-if candidates available for this verdict.</p>
          )}
        </>
      )}

      <button type="button" className="btn-secondary" onClick={() => nav("/history")}>Back to history</button>
    </main>
  );
}
