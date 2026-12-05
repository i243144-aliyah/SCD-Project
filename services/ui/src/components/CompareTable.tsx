/** Side-by-side comparison of two idea versions. */

import type { CompareResult } from "../types";

interface Props {
  data: CompareResult;
}

const DIMENSIONS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"];

export default function CompareTable({ data }: Props) {
  return (
    <div className="compare-table" data-testid="compare-table">
      <table>
        <thead>
          <tr>
            <th>Dimension</th>
            <th>Version A ({data.a.version})</th>
            <th>Version B ({data.b.version})</th>
            <th>Delta</th>
          </tr>
        </thead>
        <tbody>
          {DIMENSIONS.map((dim) => {
            const aVal = Number(
              (data.a.dimensions[dim] as Record<string, unknown>)?.["score"] ?? 0,
            );
            const bVal = Number(
              (data.b.dimensions[dim] as Record<string, unknown>)?.["score"] ?? 0,
            );
            const delta = data.deltas[dim] ?? (bVal - aVal);
            return (
              <tr key={dim}>
                <td>{dim}</td>
                <td>{aVal.toFixed(1)}</td>
                <td>{bVal.toFixed(1)}</td>
                <td className={delta > 0 ? "delta-positive" : delta < 0 ? "delta-negative" : ""}>
                  {delta > 0 ? "+" : ""}{delta.toFixed(1)}
                </td>
              </tr>
            );
          })}
        </tbody>
        <tfoot>
          <tr>
            <td><strong>Verdict</strong></td>
            <td>{data.a.verdict}</td>
            <td>{data.b.verdict}</td>
            <td />
          </tr>
        </tfoot>
      </table>
    </div>
  );
}
