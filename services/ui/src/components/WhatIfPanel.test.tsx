import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import WhatIfPanel from "./WhatIfPanel";
import type { WhatIfCandidate } from "../types";

afterEach(cleanup);

const candidates: WhatIfCandidate[] = [
  { dimension: "demand_pain", delta: 1.0, new_score: 4.5, new_verdict: "GO", stable_after: true, change: "Increase user demand evidence" },
  { dimension: "competition", delta: 0.5, new_score: 3.5, new_verdict: "PIVOT", stable_after: false },
];

test("renders candidates table", () => {
  render(<WhatIfPanel candidates={candidates} onApply={() => {}} />);
  expect(screen.getByText("demand_pain")).toBeTruthy();
  expect(screen.getByText("competition")).toBeTruthy();
  expect(screen.getByText("+1.0")).toBeTruthy();
  expect(screen.getByText("+0.5")).toBeTruthy();
});

test("Apply button calls onApply with dimension and delta", () => {
  const onApply = vi.fn();
  render(<WhatIfPanel candidates={candidates} onApply={onApply} />);
  const buttons = screen.getAllByText("Apply");
  fireEvent.click(buttons[0]);
  expect(onApply).toHaveBeenCalledWith("demand_pain", 1.0);
});

test("renders suggestion text from first candidate", () => {
  render(<WhatIfPanel candidates={candidates} onApply={() => {}} />);
  expect(screen.getByText("Increase user demand evidence")).toBeTruthy();
});

test("renders stable/unstable indicators", () => {
  render(<WhatIfPanel candidates={candidates} onApply={() => {}} />);
  expect(screen.getByText("Yes")).toBeTruthy();
  expect(screen.getByText("No")).toBeTruthy();
});
