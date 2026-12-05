import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import VerdictCard from "./VerdictCard";
import type { Verdict } from "../types";

afterEach(cleanup);

function makeVerdict(overrides: Partial<Verdict> = {}): Verdict {
  return {
    run_id: "test-run",
    verdict: "GO",
    stability: "STABLE",
    weighted_score: 3.8,
    confidence: 0.85,
    scores: [
      { dimension: "demand_pain", score: 4.0, confidence: 0.9, weight: 0.25, evidence_ids: ["e1"], reason: "Strong demand", abstained: false, extras: {} },
      { dimension: "competition", score: 3.0, confidence: 0.8, weight: 0.2, evidence_ids: ["e2"], reason: "Moderate competition", abstained: false, extras: {} },
    ],
    gates: [
      { name: "evidence", status: "pass", reason: "5 sources" },
      { name: "feasibility", status: "pass", reason: "Within hours" },
    ],
    sensitivity: { flips: [] },
    versions: { engine: "v1", rubrics: "v1", profile_weights: "v1" },
    cost_usd: 0.0012,
    trace_id: "trace-001",
    ...overrides,
  };
}

test("renders GO verdict", () => {
  render(<VerdictCard verdict={makeVerdict()} />);
  expect(screen.getByText("GO")).toBeTruthy();
  expect(screen.getByText(/3\.80/)).toBeTruthy();
});

test("renders PIVOT verdict", () => {
  render(<VerdictCard verdict={makeVerdict({ verdict: "PIVOT" })} />);
  expect(screen.getByText("PIVOT")).toBeTruthy();
});

test("renders NO_GO verdict", () => {
  render(<VerdictCard verdict={makeVerdict({ verdict: "NO_GO" })} />);
  expect(screen.getByText("NO GO")).toBeTruthy();
});

test("renders INSUFFICIENT_EVIDENCE with missing list", () => {
  render(<VerdictCard verdict={makeVerdict({
    verdict: "INSUFFICIENT_EVIDENCE",
    missing: ["Market size data", "Competitor analysis"],
  })} />);
  expect(screen.getByText("INSUFFICIENT EVIDENCE")).toBeTruthy();
  expect(screen.getByText("Market size data")).toBeTruthy();
  expect(screen.getByText(/does not guess/)).toBeTruthy();
});

test("renders BORDERLINE stability with flips", () => {
  render(<VerdictCard verdict={makeVerdict({
    stability: "BORDERLINE",
    sensitivity: { flips: [{ dimension: "risk", threshold: 2.0, current: 3.5 }] },
  })} />);
  expect(screen.getByText("BORDERLINE")).toBeTruthy();
  expect(screen.getByText(/risk.*3\.5.*2\.0/)).toBeTruthy();
});

test("renders gates table with pass and fail", () => {
  render(<VerdictCard verdict={makeVerdict({
    gates: [
      { name: "evidence", status: "pass", reason: "5 sources" },
      { name: "risk", status: "fail", reason: "FDA blocker" },
    ],
  })} />);
  expect(screen.getByText("PASS")).toBeTruthy();
  expect(screen.getByText("FAIL")).toBeTruthy();
  expect(screen.getByText("FDA blocker")).toBeTruthy();
});

test("renders abstained dimension", () => {
  render(<VerdictCard verdict={makeVerdict({
    scores: [
      { dimension: "risk", score: null, confidence: 0, weight: 0.15, evidence_ids: [], reason: "", abstained: true, extras: {} },
    ],
  })} />);
  expect(screen.getByText("ABSTAINED")).toBeTruthy();
});

test("renders weakest dimension badge", () => {
  render(<VerdictCard verdict={makeVerdict({
    weakest_dimension: "competition",
  })} />);
  expect(screen.getByText("WEAKEST")).toBeTruthy();
});

test("renders evidence links when present", () => {
  render(<VerdictCard verdict={makeVerdict({
    scores: [{
      dimension: "demand_pain",
      score: 4.0,
      confidence: 0.9,
      weight: 0.25,
      evidence_ids: ["e1"],
      evidence: [
        { id: "e1", title: "HN Post", source: "hackernews", url: "https://news.ycombinator.com/item?id=123", quote: "Users love it" },
      ],
      reason: "Strong demand",
      abstained: false,
      extras: {},
    }],
  })} />);
  expect(screen.getByText("HN Post")).toBeTruthy();
  expect(screen.getByText("hackernews")).toBeTruthy();
  expect(screen.getByText("Users love it")).toBeTruthy();
});

test("renders version label when present", () => {
  render(<VerdictCard verdict={makeVerdict({ version: 2 })} />);
  expect(screen.getByText("v2")).toBeTruthy();
});

test("renders challenge buttons when onChallenge provided", () => {
  render(<VerdictCard verdict={makeVerdict()} onChallenge={() => {}} />);
  const buttons = screen.getAllByText("Challenge");
  expect(buttons.length).toBeGreaterThan(0);
});

test("renders what-if button when onWhatIf provided", () => {
  render(<VerdictCard verdict={makeVerdict()} onWhatIf={() => {}} />);
  expect(screen.getByText("What would make this GO?")).toBeTruthy();
});
