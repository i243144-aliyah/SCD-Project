import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import CompareTable from "./CompareTable";
import type { CompareResult } from "../types";

afterEach(cleanup);

test("renders comparison table with deltas", () => {
  const data: CompareResult = {
    a: {
      idea_id: "idea_001", version: 1, verdict: "PIVOT", weighted_score: 2.5,
      dimensions: {
        demand_pain: { score: 3.0 },
        competition: { score: 2.0 },
        differentiation: { score: 2.5 },
        feasibility: { score: 3.0 },
        risk: { score: 2.0 },
        learning: { score: 3.5 },
      },
    },
    b: {
      idea_id: "idea_001", version: 2, verdict: "GO", weighted_score: 3.5,
      dimensions: {
        demand_pain: { score: 4.0 },
        competition: { score: 3.0 },
        differentiation: { score: 3.5 },
        feasibility: { score: 3.5 },
        risk: { score: 2.5 },
        learning: { score: 4.0 },
      },
    },
    deltas: { demand_pain: 1.0, competition: 1.0, differentiation: 1.0, feasibility: 0.5, risk: 0.5, learning: 0.5 },
  };

  render(<CompareTable data={data} />);
  expect(screen.getByTestId("compare-table")).toBeTruthy();
  expect(screen.getByText("PIVOT")).toBeTruthy();
  expect(screen.getByText("GO")).toBeTruthy();
  const positiveCells = screen.getAllByText(/^\+/);
  expect(positiveCells.length).toBe(6);
});

test("renders negative deltas", () => {
  const data: CompareResult = {
    a: {
      idea_id: "idea_001", version: 1, verdict: "GO", weighted_score: 3.5,
      dimensions: {
        demand_pain: { score: 4.0 },
        competition: { score: 3.0 },
        differentiation: { score: 3.0 },
        feasibility: { score: 3.0 },
        risk: { score: 3.0 },
        learning: { score: 3.0 },
      },
    },
    b: {
      idea_id: "idea_001", version: 2, verdict: "PIVOT", weighted_score: 2.5,
      dimensions: {
        demand_pain: { score: 2.0 },
        competition: { score: 2.0 },
        differentiation: { score: 2.0 },
        feasibility: { score: 2.0 },
        risk: { score: 2.0 },
        learning: { score: 2.0 },
      },
    },
    deltas: { demand_pain: -2.0, competition: -1.0, differentiation: -1.0, feasibility: -1.0, risk: -1.0, learning: -1.0 },
  };

  render(<CompareTable data={data} />);
  expect(screen.getByText("-2.0")).toBeTruthy();
  const negativeCells = screen.getAllByText(/^-/);
  expect(negativeCells.length).toBe(6);
});
