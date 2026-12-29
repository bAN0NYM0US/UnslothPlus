// SPDX-License-Identifier: AGPL-3.0-only
// Copyright 2026-present the Unsloth AI Inc. team. All rights reserved.
// UnslothPlus: client for the /api/usage endpoints (OpenRouter-priced savings/spend).

import { authFetch } from "@/features/auth";
import type {
  OpenRouterModel,
  UsageKind,
  UsageMapping,
  UsageSummary,
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authFetch(path, init);
  if (!response.ok) {
    throw new Error(`Usage request failed with ${response.status}`);
  }
  return (await response.json()) as T;
}

const jsonInit = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export function fetchUsageSummary(days: number): Promise<UsageSummary> {
  return request<UsageSummary>(`/api/usage/summary?days=${days}`);
}

export function fetchUsageMappings(): Promise<{
  mappings: UsageMapping[];
  unmatched: UsageSummary["unmatched"];
}> {
  return request("/api/usage/mappings");
}

export function saveUsageMapping(input: {
  model: string;
  openrouterId: string | null;
  kind: UsageKind | null;
}): Promise<UsageMapping> {
  return request<UsageMapping>(
    "/api/usage/mappings",
    jsonInit("PUT", {
      model: input.model,
      openrouter_id: input.openrouterId,
      kind: input.kind,
    }),
  );
}

export function refreshUsagePrices(): Promise<{
  count: number;
  fetched_at: number;
}> {
  return request("/api/usage/prices/refresh", { method: "POST" });
}

export function searchOpenRouterModels(
  query: string,
  limit = 25,
): Promise<OpenRouterModel[]> {
  const params = new URLSearchParams({ q: query, limit: String(limit) });
  return request<{ models: OpenRouterModel[] }>(
    `/api/usage/openrouter-models?${params.toString()}`,
  ).then((data) => data.models ?? []);
}
