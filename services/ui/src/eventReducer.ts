/** Reducer that turns SSE events into UI progress state. */

import type { ProgressState, RunEvent, Verdict } from "./types";

export const initialProgress: ProgressState = {
  agent: "",
  toolCalls: [],
  tokensIn: 0,
  tokensOut: 0,
  costUsd: 0,
  budgetUsed: 0,
  question: null,
  approvalRequired: null,
  verdictData: null,
  discoverResults: [],
  done: false,
  error: null,
};

export function reduceEvent(state: ProgressState, event: RunEvent): ProgressState {
  const { type, data } = event;
  switch (type) {
    case "agent_started":
      return { ...state, agent: String(data["agent"] ?? "") };
    case "tool_call":
      return { ...state, toolCalls: [...state.toolCalls, String(data["tool"] ?? "unknown")] };
    case "llm_call":
      return {
        ...state,
        tokensIn: state.tokensIn + Number(data["tokens_in"] ?? 0),
        tokensOut: state.tokensOut + Number(data["tokens_out"] ?? 0),
      };
    case "cost_update":
      return {
        ...state,
        costUsd: Number(data["cost_usd"] ?? state.costUsd),
        budgetUsed: Number(data["budget_used"] ?? state.budgetUsed),
      };
    case "question":
      return { ...state, question: String(data["text"] ?? "") };
    case "approval_required":
      return { ...state, approvalRequired: { estimate: String(data["estimate"] ?? "") } };
    case "score":
      return state;
    case "verdict":
      return { ...state, verdictData: data as unknown as Verdict };
    case "objection":
      return state;
    case "done":
      return { ...state, done: true };
    case "error":
      return { ...state, error: String(data["message"] ?? "Run failed"), done: true };
    default:
      return state;
  }
}
