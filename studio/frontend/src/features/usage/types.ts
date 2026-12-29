// SPDX-License-Identifier: AGPL-3.0-only
// Copyright 2026-present the Unsloth AI Inc. team. All rights reserved.
// UnslothPlus: usage savings/spend types (mirrors POST /api/usage responses).

export type UsageKind = "local" | "remote";
export type UsageRangeDays = 1 | 7 | 30;

export interface UsageTotals {
  requests: number;
  prompt_tokens: number;
  completion_tokens: number;
}

export interface UsageModel {
  model: string;
  requests: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  first_seen: number;
  last_seen: number;
  kind: UsageKind;
  openrouter_id: string | null;
  matched: boolean;
  cost_usd: number;
}

export interface OpenRouterSuggestion {
  id: string;
  name: string;
  score?: number;
  prompt_usd: number;
  completion_usd: number;
}

export interface OpenRouterModel extends OpenRouterSuggestion {
  context_length?: number | null;
}

export interface UnmatchedModel {
  model: string;
  kind: UsageKind;
  total_tokens: number;
  suggested: OpenRouterSuggestion[];
}

export interface DailyUsage {
  date: string;
  saved_usd: number;
  spent_usd: number;
}

export interface UsagePriceStatus {
  cached: boolean;
  count: number;
  fetched_at: number | null;
  stale: boolean;
}

export interface UsageSummary {
  currency: string;
  days: number;
  saved_usd: number;
  spent_usd: number;
  net_usd: number;
  ratio: number | null;
  local: UsageTotals;
  remote: UsageTotals;
  total_requests: number;
  total_tokens: number;
  unmatched: UnmatchedModel[];
  by_model: UsageModel[];
  daily: DailyUsage[];
  prices: UsagePriceStatus;
}

export interface UsageMapping {
  model: string;
  openrouter_id: string | null;
  kind: UsageKind | null;
  updated_at: number;
}
