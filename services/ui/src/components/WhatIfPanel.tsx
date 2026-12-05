/** Panel showing what-if candidates with Apply buttons. */

import type { WhatIfCandidate } from "../types";

interface Props {
  candidates: WhatIfCandidate[];
  onApply: (dimension: string, delta: number) => void;
}

export default function WhatIfPanel({ candidates, onApply }: Props) {
  return (
    <section className="whatif-panel" aria-labelledby="whatif-heading">
      <h3 id="whatif-heading">What would make this GO?</h3>
      <table className="whatif-table">
        <thead>
          <tr>
            <th>Dimension</th>
            <th>Change needed</th>
            <th>New score</th>
            <th>New verdict</th>
            <th>Stable?</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {candidates.map((c) => (
            <tr key={`${c.dimension}-${c.delta}`}>
              <td>{c.dimension}</td>
              <td>+{c.delta.toFixed(1)}</td>
              <td>{c.new_score.toFixed(1)}</td>
              <td>
                <span className={`verdict-badge badge-${c.new_verdict.toLowerCase()}`}>
                  {c.new_verdict.replace(/_/g, " ")}
                </span>
              </td>
              <td>{c.stable_after ? "Yes" : "No"}</td>
              <td>
                <button type="button" className="btn-sm"
                  onClick={() => onApply(c.dimension, c.delta)}>
                  Apply
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {candidates.length > 0 && candidates[0].change && (
        <p className="whatif-suggestion">{candidates[0].change}</p>
      )}
    </section>
  );
}
