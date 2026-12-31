// SPDX-License-Identifier: AGPL-3.0-only
// Copyright 2026-present the Unsloth AI Inc. team. All rights reserved.
// UnslothPlus: full Usage panel — savings vs spend over 1/7/30 days, top models,
// per-model breakdown, and manual OpenRouter matching for unmatched models.

import { Button } from "@/components/ui/button";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { ChipIcon, CloudIcon, Refresh01Icon, Search01Icon } from "@hugeicons/core-free-icons";
import { HugeiconsIcon } from "@hugeicons/react";
import { type ReactElement, useCallback, useEffect, useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts";
import {
  fetchUsageMappings,
  fetchUsageSummary,
  refreshUsagePrices,
  saveUsageMapping,
  searchOpenRouterModels,
} from "./api";
import {
  fillDaily,
  formatDayLabel,
  formatExact,
  formatPerMillion,
  formatRatio,
  formatTokens,
  formatUSD,
} from "./format";
import type {
  OpenRouterModel,
  UsageKind,
  UsageMapping,
  UsageModel,
  UsageRangeDays,
  UsageSummary,
} from "./types";

const RANGES: { days: UsageRangeDays; label: string }[] = [
  { days: 1, label: "1D" },
  { days: 7, label: "7D" },
  { days: 30, label: "30D" },
];

const CHART_CONFIG = {
  // Local/saved uses the stock Unsloth+ teal (--primary #17b88b); cloud/spent
  // uses a darker shade of the same teal so the pair stays in the app palette.
  saved_usd: { label: "Saved (local)", color: "#17b88b" },
  spent_usd: { label: "Spent (cloud)", color: "#0e6b52" },
} satisfies ChartConfig;

function KindBadge({ kind }: { kind: UsageKind }): ReactElement {
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium",
        kind === "local"
          ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
          : "bg-teal-700/15 text-teal-700 dark:text-teal-400",
      )}
    >
      <HugeiconsIcon
        icon={kind === "local" ? ChipIcon : CloudIcon}
        strokeWidth={2}
        className="size-3"
      />
      {kind === "local" ? "Local" : "Cloud"}
    </span>
  );
}

function StatCard({
  label,
  value,
  sub,
  accent,
}: {
  label: string;
  value: string;
  sub: string;
  accent?: "saved" | "spent";
}): ReactElement {
  return (
    <div className="rounded-2xl border bg-muted/30 p-4">
      <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
        {label}
      </p>
      <p
        className={cn(
          "mt-1 text-2xl font-semibold tabular-nums",
          accent === "saved" && "text-emerald-600 dark:text-emerald-400",
          accent === "spent" && "text-teal-700 dark:text-teal-400",
        )}
      >
        {value}
      </p>
      <p className="mt-1 text-xs text-muted-foreground">{sub}</p>
    </div>
  );
}

function ModelMatchRow({
  row,
  manual,
  suggested,
  expanded,
  query,
  results,
  busy,
  onToggle,
  onQueryChange,
  onSearch,
  onSaveKind,
  onPick,
  onClear,
}: {
  row: UsageModel;
  manual?: UsageMapping;
  suggested: OpenRouterModel[];
  expanded: boolean;
  query: string;
  results: OpenRouterModel[];
  busy: boolean;
  onToggle: () => void;
  onQueryChange: (value: string) => void;
  onSearch: () => void;
  onSaveKind: (kind: UsageKind) => void;
  onPick: (openrouterId: string) => void;
  onClear: () => void;
}): ReactElement {
  const [kind, setKind] = useState<UsageKind>(manual?.kind ?? row.kind);
  const priceLine = (m: OpenRouterModel) =>
    `${formatPerMillion(m.prompt_usd)} in · ${formatPerMillion(m.completion_usd)} out`;

  return (
    <div className="rounded-xl border bg-background/60">
      <button
        type="button"
        onClick={onToggle}
        className="flex w-full items-center gap-3 px-3 py-2.5 text-left"
        aria-expanded={expanded}
      >
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium" title={row.model}>
            {row.model}
          </span>
          <span className="block text-xs text-muted-foreground">
            {formatExact(row.total_tokens)} tokens · {row.requests} requests
            {row.openrouter_id ? ` · ${row.openrouter_id}` : ""}
          </span>
        </span>
        <KindBadge kind={row.kind} />
        <span
          className={cn(
            "shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium",
            row.matched
              ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
              : "bg-amber-500/15 text-amber-600 dark:text-amber-400",
          )}
        >
          {row.matched ? "Priced" : "Unmatched"}
        </span>
        <span className="shrink-0 text-xs font-medium text-primary">
          {expanded ? "Hide" : row.matched ? "Change" : "Match"}
        </span>
      </button>
      {expanded ? (
        <div className="space-y-3 border-t px-3 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-muted-foreground">Runs on</span>
            <div className="inline-flex rounded-full border p-0.5" role="group" aria-label="Where this model runs">
              {(["local", "remote"] as const).map((option) => (
                <button
                  key={option}
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    setKind(option);
                    onSaveKind(option);
                  }}
                  className={cn(
                    "rounded-full px-3 py-1 text-xs font-medium transition-colors",
                    kind === option
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {option === "local" ? "This device (local)" : "Connected cloud"}
                </button>
              ))}
            </div>
            {manual?.openrouter_id || row.openrouter_id ? (
              <Button
                type="button"
                size="xs"
                variant="outline"
                disabled={busy}
                onClick={onClear}
              >
                Clear match
              </Button>
            ) : null}
          </div>
          <form
            className="flex gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              onSearch();
            }}
          >
            <Input
              value={query}
              onChange={(event) => onQueryChange(event.target.value)}
              placeholder="Search OpenRouter models (e.g. qwen, gpt-5, llama)…"
              aria-label={`Search OpenRouter models for ${row.model}`}
            />
            <Button type="submit" size="sm" variant="dark" disabled={busy}>
              <HugeiconsIcon icon={Search01Icon} strokeWidth={2} />
              Search
            </Button>
          </form>
          {suggested.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-xs text-muted-foreground">Suggested:</span>
              {suggested.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  disabled={busy}
                  onClick={() => onPick(m.id)}
                  className="rounded-full border px-2.5 py-1 text-xs hover:bg-muted"
                  title={priceLine(m)}
                >
                  {m.name} · {priceLine(m)}
                </button>
              ))}
            </div>
          ) : null}
          {results.length > 0 ? (
            <ul className="max-h-48 space-y-1 overflow-y-auto pr-1">
              {results.map((m) => (
                <li key={m.id}>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onPick(m.id)}
                    className="flex w-full items-center justify-between gap-3 rounded-lg border px-3 py-2 text-left text-sm hover:bg-muted"
                  >
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{m.name}</span>
                      <span className="block truncate text-xs text-muted-foreground">{m.id}</span>
                    </span>
                    <span className="shrink-0 text-xs text-muted-foreground">{priceLine(m)}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-muted-foreground">
              Pick an OpenRouter listing to price this model. Local models count as
              savings at that cloud price; cloud models count as spend.
            </p>
          )}
        </div>
      ) : null}
    </div>
  );
}

export function UsageDialog({
  open,
  onOpenChange,
  onChanged,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onChanged?: () => void;
}): ReactElement {
  const [days, setDays] = useState<UsageRangeDays>(30);
  const [summary, setSummary] = useState<UsageSummary | null>(null);
  const [mappings, setMappings] = useState<Map<string, UsageMapping>>(new Map());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [refreshingPrices, setRefreshingPrices] = useState(false);
  const [expandedModel, setExpandedModel] = useState<string | null>(null);
  const [queryByModel, setQueryByModel] = useState<Record<string, string>>({});
  const [resultsByModel, setResultsByModel] = useState<Record<string, OpenRouterModel[]>>({});
  const [busyModel, setBusyModel] = useState<string | null>(null);

  const load = useCallback(async (range: number) => {
    setLoading(true);
    setError("");
    try {
      const [nextSummary, nextMappings] = await Promise.all([
        fetchUsageSummary(range),
        fetchUsageMappings().catch(() => ({ mappings: [] as UsageMapping[], unmatched: [] })),
      ]);
      setSummary(nextSummary);
      setMappings(new Map(nextMappings.mappings.map((m) => [m.model, m])));
    } catch {
      setError("Couldn't load usage. Is the Unsloth+ backend running?");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- opening the dialog is the fetch trigger; range changes call load directly.
    if (open) void load(days);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    if (!summary) return;
    const unmatchedModels = summary.unmatched.map((u) => u.model);
    const next =
      expandedModel && unmatchedModels.includes(expandedModel)
        ? expandedModel
        : (unmatchedModels[0] ?? null);
    // Keep the first unmatched model open as the matching entry point.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (next !== expandedModel) setExpandedModel(next);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [summary]);

  const daily = useMemo(
    () => (summary ? fillDaily(summary) : []),
    [summary],
  );

  const saveMapping = async (
    row: UsageModel,
    openrouterId: string | null,
    kind: UsageKind | null,
  ) => {
    setBusyModel(row.model);
    setError("");
    try {
      await saveUsageMapping({ model: row.model, openrouterId, kind });
      await load(days);
      onChanged?.();
    } catch {
      setError("Couldn't save that match. Please try again.");
    } finally {
      setBusyModel(null);
    }
  };

  const searchFor = async (model: string) => {
    setBusyModel(model);
    try {
      const results = await searchOpenRouterModels(queryByModel[model] ?? "");
      setResultsByModel((prev) => ({ ...prev, [model]: results }));
    } catch {
      setError("OpenRouter search failed. Try refreshing prices first.");
    } finally {
      setBusyModel(null);
    }
  };

  const refreshPrices = async () => {
    setRefreshingPrices(true);
    setError("");
    try {
      await refreshUsagePrices();
      await load(days);
      onChanged?.();
    } catch {
      setError("Couldn't refresh OpenRouter prices (network unreachable?).");
    } finally {
      setRefreshingPrices(false);
    }
  };

  const both = (summary?.saved_usd ?? 0) > 0 && (summary?.spent_usd ?? 0) > 0;
  const unmatchedByModel = new Map(
    (summary?.unmatched ?? []).map((u) => [u.model, u.suggested]),
  );
  const mostUsed = [...(summary?.by_model ?? [])]
    .sort((a, b) => b.requests - a.requests)
    .slice(0, 5);
  const mostTokens = [...(summary?.by_model ?? [])]
    .sort((a, b) => b.total_tokens - a.total_tokens)
    .slice(0, 5);

  const renderRow = (row: UsageModel) => (
    <ModelMatchRow
      key={`${row.model}|${row.kind}|${mappings.get(row.model)?.openrouter_id ?? ""}|${row.openrouter_id ?? ""}`}
      row={row}
      manual={mappings.get(row.model)}
      suggested={(unmatchedByModel.get(row.model) ?? []) as OpenRouterModel[]}
      expanded={expandedModel === row.model}
      query={queryByModel[row.model] ?? ""}
      results={resultsByModel[row.model] ?? []}
      busy={busyModel === row.model}
      onToggle={() =>
        setExpandedModel((prev) => (prev === row.model ? null : row.model))
      }
      onQueryChange={(value) =>
        setQueryByModel((prev) => ({ ...prev, [row.model]: value }))
      }
      onSearch={() => void searchFor(row.model)}
      onSaveKind={(kind) =>
        void saveMapping(row, mappings.get(row.model)?.openrouter_id ?? null, kind)
      }
      onPick={(openrouterId) =>
        void saveMapping(row, openrouterId, mappings.get(row.model)?.kind ?? row.kind)
      }
      onClear={() =>
        void saveMapping(row, null, mappings.get(row.model)?.kind ?? row.kind)
      }
    />
  );

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-3xl lg:max-w-4xl">
        <DialogHeader>
          <DialogTitle>Usage</DialogTitle>
          <DialogDescription>
            Local inference is priced at the matching OpenRouter cloud rate and
            counted as saved; connected cloud inference counts as spent. Prices
            in USD — matching a model reprices its history.
          </DialogDescription>
        </DialogHeader>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-full border p-0.5" role="group" aria-label="Usage range">
            {RANGES.map((range) => (
              <button
                key={range.days}
                type="button"
                onClick={() => {
                  setDays(range.days);
                  void load(range.days);
                }}
                className={cn(
                  "rounded-full px-3.5 py-1.5 text-sm font-medium transition-colors",
                  days === range.days
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:text-foreground",
                )}
                aria-pressed={days === range.days}
              >
                {range.label}
              </button>
            ))}
          </div>
          <span className="text-xs text-muted-foreground">
            {summary
              ? `${formatExact(summary.total_requests)} requests · ${formatTokens(summary.total_tokens)} tokens`
              : "Last 30 days"}
          </span>
          <span className="ms-auto" />
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={refreshingPrices || loading}
            onClick={() => void refreshPrices()}
          >
            <HugeiconsIcon icon={Refresh01Icon} strokeWidth={2} className={cn(refreshingPrices && "animate-spin")} />
            Refresh prices
          </Button>
        </div>

        {error ? (
          <p className="rounded-xl border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
            {error}
          </p>
        ) : null}

        {loading && !summary ? (
          <p className="py-10 text-center text-sm text-muted-foreground">Loading usage…</p>
        ) : summary ? (
          <div className="space-y-6">
            <div className="grid gap-3 sm:grid-cols-3">
              <StatCard
                label="Saved on this device"
                value={formatUSD(summary.saved_usd)}
                sub={`${formatExact(summary.local.requests)} local requests · no API bill`}
                accent="saved"
              />
              <StatCard
                label="Spent on cloud"
                value={formatUSD(summary.spent_usd)}
                sub={`${formatExact(summary.remote.requests)} cloud requests`}
                accent="spent"
              />
              <StatCard
                label={both ? "Savings offset" : "Net"}
                value={both ? formatRatio(summary.ratio) : formatUSD(summary.net_usd)}
                sub={
                  both
                    ? `${formatUSD(summary.saved_usd)} saved covers ${formatUSD(summary.spent_usd)} spent · net ${formatUSD(summary.net_usd)}`
                    : summary.net_usd >= 0
                      ? "Ahead of cloud pricing so far"
                      : "Cloud spend exceeds local savings"
                }
              />
            </div>

            <p className="text-xs text-muted-foreground">
              {summary.prices.cached
                ? `OpenRouter prices: ${formatExact(summary.prices.count)} models cached`
                : "OpenRouter prices not downloaded yet — hit “Refresh prices”."}
              {summary.prices.fetched_at
                ? ` · updated ${new Date(summary.prices.fetched_at * 1000).toLocaleString()}`
                : ""}
              {summary.prices.stale ? " · stale" : ""}
            </p>

            <section>
              <h3 className="mb-2 text-sm font-semibold">Daily saved vs spent</h3>
              <ChartContainer config={CHART_CONFIG} className="aspect-auto h-56 w-full">
                <BarChart data={daily} accessibilityLayer={true} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                  <CartesianGrid vertical={false} />
                  <XAxis
                    dataKey="date"
                    tickLine={false}
                    axisLine={false}
                    tickMargin={8}
                    minTickGap={24}
                    tickFormatter={formatDayLabel}
                  />
                  <YAxis
                    tickLine={false}
                    axisLine={false}
                    tickMargin={8}
                    width={52}
                    tickFormatter={(value: number) => `$${value}`}
                  />
                  <ChartTooltip
                    content={
                      <ChartTooltipContent
                        formatter={(value, name) => [
                          formatUSD(Number(value)),
                          name === "spent_usd" ? "Spent (cloud)" : "Saved (local)",
                        ]}
                      />
                    }
                  />
                  <Bar dataKey="saved_usd" maxBarSize={36} radius={[4, 4, 0, 0]} fill="var(--color-saved_usd)" />
                  <Bar dataKey="spent_usd" maxBarSize={36} radius={[4, 4, 0, 0]} fill="var(--color-spent_usd)" />
                </BarChart>
              </ChartContainer>
            </section>

            <div className="grid gap-3 md:grid-cols-2">
              <section className="rounded-2xl border p-4">
                <h3 className="mb-3 text-sm font-semibold">Most used models</h3>
                {mostUsed.length === 0 ? (
                  <p className="text-sm text-muted-foreground">No requests recorded yet.</p>
                ) : (
                  <ol className="space-y-2">
                    {mostUsed.map((m) => (
                      <li key={m.model} className="flex items-center gap-2 text-sm">
                        <span className="min-w-0 flex-1 truncate" title={m.model}>{m.model}</span>
                        <KindBadge kind={m.kind} />
                        <span className="shrink-0 tabular-nums text-muted-foreground">
                          {formatExact(m.requests)} req
                        </span>
                      </li>
                    ))}
                  </ol>
                )}
              </section>
              <section className="rounded-2xl border p-4">
                <h3 className="mb-3 text-sm font-semibold">Most tokens</h3>
                {mostTokens.length === 0 ? (
                  <p className="text-sm text-muted-foreground">No tokens recorded yet.</p>
                ) : (
                  <ol className="space-y-2">
                    {mostTokens.map((m) => (
                      <li key={m.model} className="flex items-center gap-2 text-sm">
                        <span className="min-w-0 flex-1 truncate" title={m.model}>{m.model}</span>
                        <KindBadge kind={m.kind} />
                        <span className="shrink-0 tabular-nums text-muted-foreground">
                          {formatTokens(m.total_tokens)} tok
                        </span>
                      </li>
                    ))}
                  </ol>
                )}
              </section>
            </div>

            <section>
              <h3 className="mb-2 text-sm font-semibold">All models</h3>
              <div className="overflow-x-auto rounded-2xl border">
                <div className="min-w-[680px]">
                  <div className="grid grid-cols-[2fr_0.8fr_0.7fr_1fr_1fr_1.4fr] gap-3 border-b bg-muted/40 px-4 py-2 text-xs font-medium text-muted-foreground">
                    <span>Model</span><span>Type</span><span>Requests</span>
                    <span>Tokens (in / out)</span><span>Saved / spent</span><span>OpenRouter match</span>
                  </div>
                  {summary.by_model.length === 0 ? (
                    <p className="px-4 py-6 text-sm text-muted-foreground">
                      Nothing recorded in this range yet — finished chats and API calls appear here.
                    </p>
                  ) : (
                    summary.by_model.map((m) => (
                      <div
                        key={m.model}
                        className="grid grid-cols-[2fr_0.8fr_0.7fr_1fr_1fr_1.4fr] items-center gap-3 border-b px-4 py-2.5 text-sm last:border-b-0"
                      >
                        <span className="truncate font-medium" title={m.model}>{m.model}</span>
                        <KindBadge kind={m.kind} />
                        <span className="tabular-nums">{formatExact(m.requests)}</span>
                        <span className="tabular-nums text-muted-foreground">
                          {formatTokens(m.prompt_tokens)} / {formatTokens(m.completion_tokens)}
                        </span>
                        <span className="whitespace-nowrap tabular-nums">
                          <span className="text-muted-foreground">{m.kind === "local" ? "saved" : "spent"} </span>
                          {formatUSD(m.cost_usd)}
                        </span>
                        <span className="truncate text-xs" title={m.openrouter_id ?? undefined}>
                          {m.openrouter_id ?? <span className="text-amber-600 dark:text-amber-400">Unmatched</span>}
                        </span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </section>

            <section className="space-y-2">
              <div>
                <h3 className="text-sm font-semibold">Model matching</h3>
                <p className="text-xs text-muted-foreground">
                  Unmatched models aren’t priced yet. Match any model — local or
                  from a connected cloud provider — to an OpenRouter listing, or
                  set whether it runs locally or in the cloud.
                </p>
              </div>
              {summary.unmatched.length === 0 ? (
                <p className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-sm">
                  All recorded models in this range are priced.
                </p>
              ) : (
                summary.unmatched.map((u) => {
                  const row = summary.by_model.find((m) => m.model === u.model);
                  return row ? renderRow(row) : null;
                })
              )}
              {summary.by_model.some((m) => m.matched) ? (
                <details>
                  <summary className="cursor-pointer text-sm font-medium text-muted-foreground hover:text-foreground">
                    Adjust a priced model
                  </summary>
                  <div className="mt-2 space-y-2">
                    {summary.by_model.filter((m) => m.matched).map(renderRow)}
                  </div>
                </details>
              ) : null}
            </section>
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
