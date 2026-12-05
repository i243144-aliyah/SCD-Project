/** Live progress display during a run. */

import type { ProgressState } from "../types";

interface Props {
  state: ProgressState;
}

export default function LiveProgress({ state }: Props) {
  const budgetPct = Math.min(100, state.budgetUsed * 100);

  return (
    <section aria-labelledby="progress-heading">
      <h2 id="progress-heading">Run Progress</h2>
      {state.agent && <p>Current agent: <strong>{state.agent}</strong></p>}
      {state.toolCalls.length > 0 && (
        <details>
          <summary>Tool calls ({state.toolCalls.length})</summary>
          <ol aria-live="polite">
            {state.toolCalls.map((tool, i) => <li key={i}>{tool}</li>)}
          </ol>
        </details>
      )}
      <div className="budget-bar" role="progressbar" aria-valuenow={budgetPct} aria-valuemin={0} aria-valuemax={100}>
        <div className="budget-fill" style={{ width: `${budgetPct}%` }} />
        <span className="budget-label">Budget: {budgetPct.toFixed(0)}%</span>
      </div>
      {state.costUsd > 0 && <p className="cost-info">Cost: ${state.costUsd.toFixed(4)}</p>}
      {state.error && <p role="alert" className="error-message">{state.error}</p>}
      {state.done && !state.error && <p className="done-message">Run complete.</p>}
    </section>
  );
}
