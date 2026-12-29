// SPDX-License-Identifier: AGPL-3.0-only
// Copyright 2026-present the Unsloth AI Inc. team. All rights reserved.
// UnslothPlus: compact Usage indicator above the user in the bottom-left
// sidebar. Local-only usage shows savings; cloud-only shows spend; using
// both shows savings, spend and how far savings offset the bill.

import { useSidebar } from "@/components/ui/sidebar";
import { cn } from "@/lib/utils";
import { DashboardCircleIcon } from "@hugeicons/core-free-icons";
import { HugeiconsIcon } from "@hugeicons/react";
import { type ReactElement, useCallback, useEffect, useState } from "react";
import { fetchUsageSummary } from "./api";
import { formatRatio, formatUSD } from "./format";
import type { UsageSummary } from "./types";
import { UsageDialog } from "./usage-dialog";

const POLL_MS = 60_000;

export function SidebarUsage(): ReactElement {
  const { isMobile, setOpenMobile } = useSidebar();
  const [summary, setSummary] = useState<UsageSummary | null>(null);
  const [open, setOpen] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setSummary(await fetchUsageSummary(30));
    } catch {
      setSummary(null);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch on mount, then poll.
    void refresh();
    const timer = window.setInterval(() => {
      if (!document.hidden) void refresh();
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const saved = summary?.saved_usd ?? 0;
  const spent = summary?.spent_usd ?? 0;
  const both = saved > 0 && spent > 0;
  const unmatched = summary?.unmatched.length ?? 0;

  const headline = !summary ? (
    "Open breakdown"
  ) : both ? (
    <>
      <span className="text-emerald-600 dark:text-emerald-400">
        Saved {formatUSD(saved)}
      </span>
      <span className="text-muted-foreground"> · </span>
      <span className="text-rose-600 dark:text-rose-400">
        Spent {formatUSD(spent)}
      </span>
    </>
  ) : saved > 0 ? (
    <span className="text-emerald-600 dark:text-emerald-400">
      Saved {formatUSD(saved)}
    </span>
  ) : spent > 0 ? (
    <span className="text-rose-600 dark:text-rose-400">
      Spent {formatUSD(spent)}
    </span>
  ) : (
    "$0 priced yet"
  );

  const subline = !summary
    ? "last 30 days"
    : both
      ? `${formatRatio(summary.ratio)} offset · net ${formatUSD(summary.net_usd)}`
      : saved > 0
        ? "vs cloud pricing · 30d"
        : spent > 0
          ? "cloud API spend · 30d"
          : "tap to open the breakdown";

  const dotClass = !summary
    ? "bg-muted-foreground/50"
    : saved > 0 && saved >= spent
      ? "bg-emerald-500"
      : spent > 0
        ? "bg-rose-500"
        : "bg-muted-foreground/50";

  return (
    <>
      <button
        type="button"
        onClick={() => {
          if (isMobile) setOpenMobile(false);
          setOpen(true);
        }}
        aria-label={`Usage: ${subline}. Open the usage breakdown.`}
        title="Usage — savings vs cloud spend (last 30 days)"
        className={cn(
          "relative flex w-full items-center gap-[calc(9px*var(--ui-space-scale,1))] rounded-[14px] px-2.5 py-2 text-left transition-colors",
          "hover:bg-[rgb(0_0_0_/_calc(0.06*var(--contrast-wash-gain,1)))] dark:hover:bg-[rgb(255_255_255_/_calc(0.08*var(--contrast-wash-gain,1)))]",
          "focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring",
          "group-data-[collapsible=icon]:mx-auto group-data-[collapsible=icon]:size-[calc(34px*var(--ui-space-scale,1))] group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:rounded-full group-data-[collapsible=icon]:p-0",
        )}
      >
        <span className="flex size-[calc(32px*var(--ui-space-scale,1))] shrink-0 items-center justify-center rounded-full bg-muted text-muted-foreground group-data-[collapsible=icon]:bg-transparent">
          <HugeiconsIcon icon={DashboardCircleIcon} strokeWidth={1.75} className="size-[18px]" />
        </span>
        <span className="flex min-w-0 flex-1 flex-col leading-tight group-data-[collapsible=icon]:hidden">
          <span className="text-[11px] font-medium tracking-wide text-muted-foreground uppercase">
            Usage{unmatched > 0 ? ` · ${unmatched} unmatched` : ""}
          </span>
          <span className="truncate text-sm font-semibold tabular-nums">{headline}</span>
          <span className="truncate text-[11px] text-muted-foreground">{subline}</span>
        </span>
        <span
          aria-hidden="true"
          className={cn(
            "absolute top-[calc(8px*var(--ui-space-scale,1))] right-[calc(8px*var(--ui-space-scale,1))] size-2 rounded-full group-data-[collapsible=icon]:top-0.5 group-data-[collapsible=icon]:right-0.5",
            dotClass,
          )}
        />
      </button>
      <UsageDialog open={open} onOpenChange={setOpen} onChanged={() => void refresh()} />
    </>
  );
}
