// SPDX-License-Identifier: AGPL-3.0-only
// Copyright 2026-present the Unsloth AI Inc. team. All rights reserved.
// UnslothPlus: formatting helpers for the usage panel (USD for now; currency
// conversion is a later phase).

import type { DailyUsage, UsageSummary } from "./types";

export function formatUSD(value: number): string {
  const abs = Math.abs(value);
  const digits = abs === 0 ? 2 : abs >= 1 ? 2 : abs >= 0.01 ? 4 : 6;
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);
}

/** Per-token OpenRouter prices are tiny; show $/1M tokens for readability. */
export function formatPerMillion(perToken: number): string {
  if (!perToken) return "$0";
  const perMillion = perToken * 1_000_000;
  return `${formatUSD(perMillion)}/1M`;
}

export function formatTokens(value: number): string {
  return new Intl.NumberFormat("en-US", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(value);
}

export function formatExact(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}

export function formatRatio(ratio: number | null): string {
  if (ratio === null || !Number.isFinite(ratio)) return "—";
  return `${ratio.toFixed(2)}×`;
}

function localDateKey(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

/** Fill zero-cost days so the chart spans the whole selected window. */
export function fillDaily(
  summary: Pick<UsageSummary, "daily" | "days">,
): DailyUsage[] {
  const byDate = new Map(summary.daily.map((point) => [point.date, point]));
  const points: DailyUsage[] = [];
  const today = new Date();
  for (let offset = summary.days - 1; offset >= 0; offset -= 1) {
    const date = new Date(today);
    date.setDate(today.getDate() - offset);
    const key = localDateKey(date);
    points.push(byDate.get(key) ?? { date: key, saved_usd: 0, spent_usd: 0 });
  }
  return points;
}

export function formatDayLabel(isoDate: string): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  if (!year || !month || !day) return isoDate;
  return new Date(year, month - 1, day).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
}
