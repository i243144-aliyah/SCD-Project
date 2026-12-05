import { expect, test } from "vitest";
import { initialProgress, reduceEvent } from "./eventReducer";
import type { RunEvent } from "./types";

function event(type: string, data: Record<string, unknown> = {}): RunEvent {
  return { run_id: "test-run", type, data };
}

test("initial state has expected defaults", () => {
  expect(initialProgress.agent).toBe("");
  expect(initialProgress.toolCalls).toEqual([]);
  expect(initialProgress.discoverResults).toEqual([]);
  expect(initialProgress.done).toBe(false);
});

test("agent_started sets agent name", () => {
  const state = reduceEvent(initialProgress, event("agent_started", { agent: "scorer" }));
  expect(state.agent).toBe("scorer");
});

test("tool_call appends to list", () => {
  let state = reduceEvent(initialProgress, event("tool_call", { tool: "kb_search" }));
  state = reduceEvent(state, event("tool_call", { tool: "scorer" }));
  expect(state.toolCalls).toEqual(["kb_search", "scorer"]);
});

test("llm_call accumulates tokens", () => {
  let state = reduceEvent(initialProgress, event("llm_call", { tokens_in: 100, tokens_out: 50 }));
  state = reduceEvent(state, event("llm_call", { tokens_in: 200, tokens_out: 75 }));
  expect(state.tokensIn).toBe(300);
  expect(state.tokensOut).toBe(125);
});

test("cost_update sets cost and budget", () => {
  const state = reduceEvent(initialProgress, event("cost_update", { cost_usd: 0.005, budget_used: 0.3 }));
  expect(state.costUsd).toBe(0.005);
  expect(state.budgetUsed).toBe(0.3);
});

test("question sets question text", () => {
  const state = reduceEvent(initialProgress, event("question", { text: "What platform?" }));
  expect(state.question).toBe("What platform?");
});

test("approval_required sets estimate", () => {
  const state = reduceEvent(initialProgress, event("approval_required", { estimate: "$0.05" }));
  expect(state.approvalRequired).toEqual({ estimate: "$0.05" });
});

test("verdict sets verdict data", () => {
  const verdictData = { verdict: "GO", weighted_score: 3.5 };
  const state = reduceEvent(initialProgress, event("verdict", verdictData));
  expect(state.verdictData).toBeTruthy();
});

test("done sets done flag", () => {
  const state = reduceEvent(initialProgress, event("done"));
  expect(state.done).toBe(true);
});

test("error sets error and done", () => {
  const state = reduceEvent(initialProgress, event("error", { message: "timeout" }));
  expect(state.error).toBe("timeout");
  expect(state.done).toBe(true);
});

test("objection event is handled without crash", () => {
  const state = reduceEvent(initialProgress, event("objection", { dimension: "risk" }));
  expect(state).toEqual(initialProgress);
});

test("unknown event type is ignored", () => {
  const state = reduceEvent(initialProgress, event("some_future_event", { foo: 1 }));
  expect(state).toEqual(initialProgress);
});
