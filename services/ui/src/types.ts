/** Shared TypeScript types for the UI. */

declare global {
  interface Window {
    __CONFIG__?: { API_BASE_URL?: string };
  }
}

export interface Profile {
  skills: string[];
  hours_per_week: number;
  weeks_available: number;
  team_size: number;
  compute: string;
  goal: string;
  interests: string[];
  profile_version?: number;
}

export interface RunEvent {
  run_id: string;
  type: string;
  data: Record<string, unknown>;
}

export interface EvidenceLink {
  id: string;
  title: string;
  source: string;
  url: string;
  quote?: string;
}

export interface DimensionScore {
  dimension: string;
  score: number | null;
  confidence: number;
  weight: number;
  evidence_ids: string[];
  evidence?: EvidenceLink[];
  reason: string;
  abstained: boolean;
  extras: Record<string, unknown>;
}

export interface Gate {
  name: string;
  status: "pass" | "fail" | "not_run";
  reason: string;
}

export interface SensitivityFlip {
  dimension: string;
  threshold: number;
  current: number;
}

export interface Sensitivity {
  flips: SensitivityFlip[];
}

export interface WhatIfCandidate {
  dimension: string;
  delta: number;
  new_score: number;
  new_verdict: string;
  stable_after: boolean;
  change?: string;
}

export interface Verdict {
  run_id: string;
  idea_id?: string;
  version?: number;
  verdict: "GO" | "PIVOT" | "NO_GO" | "INSUFFICIENT_EVIDENCE";
  stability: "STABLE" | "BORDERLINE";
  weighted_score: number;
  confidence: number;
  scores: DimensionScore[];
  gates: Gate[];
  sensitivity: Sensitivity;
  what_if_candidates?: WhatIfCandidate[];
  missing?: string[];
  weakest_dimension?: string;
  versions: {
    engine: string;
    rubrics: string;
    profile_weights: string;
  };
  cost_usd: number;
  trace_id: string;
}

export interface IdeaHistory {
  idea_id: string;
  title: string;
  latest_version: number;
  latest_verdict: string;
}

export interface IdeaVersion {
  version: number;
  verdict: string;
  weighted_score: number;
  created_at: string;
}

export interface ChallengeResult {
  dimension: string;
  accepted: boolean;
  reason: string;
  score_change?: number;
  new_verdict?: Verdict;
}

export interface CompareResult {
  a: { idea_id: string; version: number; verdict: string; weighted_score: number; dimensions: Record<string, Record<string, unknown>> };
  b: { idea_id: string; version: number; verdict: string; weighted_score: number; dimensions: Record<string, Record<string, unknown>> };
  deltas: Record<string, number>;
}

export type ProgressState = {
  agent: string;
  toolCalls: string[];
  tokensIn: number;
  tokensOut: number;
  costUsd: number;
  budgetUsed: number;
  question: string | null;
  approvalRequired: { estimate: string } | null;
  verdictData: Verdict | null;
  discoverResults: Array<Record<string, unknown>>;
  done: boolean;
  error: string | null;
};
