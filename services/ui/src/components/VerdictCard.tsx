/** Verdict card — shows the full verdict with scores, gates, evidence links. */

import type { Verdict } from "../types";

const badgeClass: Record<string, string> = {
  GO: "badge-go",
  PIVOT: "badge-pivot",
  NO_GO: "badge-nogo",
  INSUFFICIENT_EVIDENCE: "badge-insufficient",
};

interface Props {
  verdict: Verdict;
  onChallenge?: (dimension: string) => void;
  onWhatIf?: () => void;
}

export default function VerdictCard({ verdict, onChallenge, onWhatIf }: Props) {
  const cls = badgeClass[verdict.verdict] ?? "badge-nogo";

  return (
    <div className="verdict-card" data-testid="verdict-card">
      <div className="verdict-header">
        <span className={`verdict-badge ${cls}`}>{verdict.verdict.replace(/_/g, " ")}</span>
        {verdict.stability === "BORDERLINE" && (
          <span className="stability-badge">BORDERLINE</span>
        )}
        {verdict.version != null && (
          <span className="version-label">v{verdict.version}</span>
        )}
      </div>

      <div className="verdict-score">
        <strong>Score:</strong> {verdict.weighted_score.toFixed(2)} · Confidence: {verdict.confidence.toFixed(2)}
      </div>

      {verdict.verdict === "INSUFFICIENT_EVIDENCE" && verdict.missing && (
        <div className="missing-evidence" role="alert">
          <h3>Missing Evidence</h3>
          <p>The system does not guess — the following evidence was lacking:</p>
          <ul>
            {verdict.missing.map((item, i) => <li key={i}>{item}</li>)}
          </ul>
        </div>
      )}

      <section aria-labelledby="gates-heading">
        <h3 id="gates-heading">Gates</h3>
        <table className="gates-table">
          <thead>
            <tr><th>Gate</th><th>Status</th><th>Reason</th></tr>
          </thead>
          <tbody>
            {verdict.gates.map((gate) => (
              <tr key={gate.name} data-status={gate.status}>
                <td>{gate.name}</td>
                <td><span className={`gate-${gate.status}`}>{gate.status.toUpperCase()}</span></td>
                <td>{gate.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section aria-labelledby="dimensions-heading">
        <h3 id="dimensions-heading">Dimensions</h3>
        {verdict.scores.map((dim) => (
          <div key={dim.dimension} className="dimension-row">
            <div className="dimension-header">
              <strong>{dim.dimension}</strong>
              {dim.abstained && <span className="abstained-badge">ABSTAINED</span>}
              {dim.dimension === verdict.weakest_dimension && (
                <span className="weakest-badge">WEAKEST</span>
              )}
              {onChallenge && !dim.abstained && (
                <button type="button" className="btn-sm" onClick={() => onChallenge(dim.dimension)}>
                  Challenge
                </button>
              )}
            </div>
            {!dim.abstained && dim.score != null && (
              <div className="score-bar">
                <div className="score-fill" style={{ width: `${(dim.score / 5) * 100}%` }} />
                <span>{dim.score.toFixed(1)} / 5</span>
              </div>
            )}
            <p className="dimension-detail">
              Confidence: {dim.confidence.toFixed(2)} · Weight: {dim.weight}
              {dim.evidence_ids.length > 0 && ` · ${dim.evidence_ids.length} evidence`}
            </p>
            {dim.reason && <p className="dimension-reason">{dim.reason}</p>}

            {dim.evidence && dim.evidence.length > 0 && (
              <ul className="evidence-list">
                {dim.evidence.map((ev) => (
                  <li key={ev.id} className="evidence-item">
                    <a href={ev.url} target="_blank" rel="noopener noreferrer">
                      {ev.title}
                    </a>
                    <small className="evidence-source">{ev.source}</small>
                    {ev.quote && <blockquote className="evidence-quote">{ev.quote}</blockquote>}
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </section>

      {verdict.sensitivity.flips.length > 0 && verdict.stability === "BORDERLINE" && (
        <section>
          <h3>What would flip this?</h3>
          <ul>
            {verdict.sensitivity.flips.map((flip, i) => (
              <li key={i}>
                {flip.dimension}: current {flip.current.toFixed(1)} → needs {flip.threshold.toFixed(1)}
              </li>
            ))}
          </ul>
        </section>
      )}

      {onWhatIf && (
        <button type="button" className="btn-primary" onClick={onWhatIf}>
          What would make this GO?
        </button>
      )}

      <footer className="verdict-footer">
        <small>
          Cost: ${verdict.cost_usd.toFixed(4)} ·
          Trace: {verdict.trace_id} ·
          Engine: {verdict.versions.engine} ·
          Rubrics: {verdict.versions.rubrics}
        </small>
      </footer>
    </div>
  );
}
