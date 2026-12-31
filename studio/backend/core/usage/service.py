# SPDX-License-Identifier: AGPL-3.0-only
# Copyright 2026-present the Unsloth AI Inc. team. All rights reserved.
# UnslothPlus usage accounting: every finished request is recorded once; costs are
# computed at read time from OpenRouter prices + manual mappings, so fixing a match
# retroactively reprices history. Local inference counts as savings (the same tokens
# priced at the matched cloud model), remote inference as spend.

from __future__ import annotations

import logging
import time
from collections import defaultdict
from datetime import datetime
from typing import Any, Optional

from core.usage import pricing
from storage import usage_db

logger = logging.getLogger(__name__)

_REMOTE_PREFIXES = (
    "openai/", "anthropic/", "google/", "x-ai/", "deepseek/", "meta-llama/",
    "mistralai/", "cohere/", "perplexity/", "amazon/", "microsoft/", "groq/",
    "together/", "fireworks/", "qwen/", "bytedance/", "moonshotai/", "z-ai/",
    "xiaomi/", "nvidia/", "openrouter/",
)
_AUTO_MATCH_MIN = 0.72


def record_entry(entry: dict[str, Any]) -> None:
    """ApiMonitor listener: persist one finished request. Never raises."""
    try:
        if entry.get("kind") not in (None, "request"):
            return
        finished_at = entry.get("finished_at")
        ts_ms = int(finished_at * 1000) if finished_at else int(time.time() * 1000)
        usage_db.record_event(
            event_id=str(entry.get("id") or ""),
            ts_ms=ts_ms,
            model=str(entry.get("model") or "default"),
            prompt_tokens=int(entry.get("prompt_tokens") or 0),
            completion_tokens=int(entry.get("completion_tokens") or 0),
            total_tokens=int(entry.get("total_tokens") or 0),
            endpoint=str(entry.get("endpoint") or ""),
            via_api_key=bool(entry.get("via_api_key")),
            status=str(entry.get("status") or ""),
            via_provider=bool(entry.get("via_provider")),
        )
    except Exception:  # noqa: BLE001 - usage recording must never break inference
        logger.warning("usage record failed", exc_info=True)


def _remote_provider_models() -> set[str]:
    try:
        from core.inference.external_provider import list_provider_models  # noqa: F401  (probe import)

        return set()
    except Exception:  # noqa: BLE001 - optional signal only
        return set()


def heuristic_kind(model: str) -> str:
    """Fallback only, for events recorded before via_provider existed."""
    m = (model or "").lower()
    if m.endswith(":free") or "-free" in m:
        return "remote"
    if any(m.startswith(p) for p in _REMOTE_PREFIXES):
        return "remote"
    if m in _remote_provider_models():
        return "remote"
    return "local"


def summary(days: int = 30) -> dict[str, Any]:
    days = max(1, min(365, int(days or 30)))
    since = int(time.time() * 1000) - days * 86_400_000
    events = usage_db.list_events_since(since)
    mappings = {m["model"]: m for m in usage_db.list_mappings()}
    cache = pricing.ensure_prices()

    by_model: dict[str, dict[str, Any]] = {}
    daily: dict[str, dict[str, float]] = defaultdict(lambda: {"saved_usd": 0.0, "spent_usd": 0.0})
    ev_via_provider: dict[str, bool] = {}
    for ev in events:
        model = ev["model"]
        ev_via_provider[model] = bool(ev_via_provider.get(model)) or bool(
            ev.get("via_provider")
        )
        agg = by_model.setdefault(
            model,
            {"model": model, "requests": 0, "prompt_tokens": 0, "completion_tokens": 0,
             "total_tokens": 0, "first_seen": ev["ts"], "last_seen": ev["ts"]},
        )
        agg["requests"] += 1
        agg["prompt_tokens"] += int(ev["prompt_tokens"] or 0)
        agg["completion_tokens"] += int(ev["completion_tokens"] or 0)
        agg["total_tokens"] += int(ev["total_tokens"] or 0)
        agg["first_seen"] = min(agg["first_seen"], ev["ts"])
        agg["last_seen"] = max(agg["last_seen"], ev["ts"])

    saved = spent = 0.0
    local = {"requests": 0, "prompt_tokens": 0, "completion_tokens": 0}
    remote = {"requests": 0, "prompt_tokens": 0, "completion_tokens": 0}
    unmatched: list[dict[str, Any]] = []
    for model, agg in by_model.items():
        mapping = mappings.get(model) or {}
        # UnslothPlus: the recorded flag is the truth — proxied connector calls
        # (OpenRouter etc.) are cloud spend; local engines, including calls that
        # arrive over Unsloth Remote, are local savings. Heuristic only fills in
        # events recorded before the flag existed.
        kind = "remote" if ev_via_provider.get(model) else (
            mapping.get("kind") or heuristic_kind(model)
        )
        agg["kind"] = kind
        price = None
        matched_id = mapping.get("openrouter_id")
        matched = bool(matched_id)
        if matched_id:
            price = pricing.by_id(matched_id, cache)
        if price is None and cache:
            best, score = pricing.match(model, cache)
            if best is not None and score >= _AUTO_MATCH_MIN:
                price = best
                matched_id = best["id"]
                matched = True
        agg["openrouter_id"] = matched_id
        agg["matched"] = matched and price is not None
        cost = 0.0
        if price is not None:
            cost = agg["prompt_tokens"] * float(price.get("prompt_usd") or 0.0) + \
                agg["completion_tokens"] * float(price.get("completion_usd") or 0.0)
        agg["cost_usd"] = round(cost, 6)
        if kind == "remote":
            remote["requests"] += agg["requests"]
            remote["prompt_tokens"] += agg["prompt_tokens"]
            remote["completion_tokens"] += agg["completion_tokens"]
            spent += cost
        else:
            local["requests"] += agg["requests"]
            local["prompt_tokens"] += agg["prompt_tokens"]
            local["completion_tokens"] += agg["completion_tokens"]
            saved += cost
        if price is None and agg["total_tokens"] > 0:
            unmatched.append(
                {
                    "model": model,
                    "kind": kind,
                    "total_tokens": agg["total_tokens"],
                    "suggested": pricing.suggestions(model, cache),
                }
            )
    # Daily series needs per-event pricing; recompute cheaply from the same rules.
    price_by_model: dict[str, Optional[dict[str, Any]]] = {}
    kind_by_model: dict[str, str] = {m: a["kind"] for m, a in by_model.items()}
    for model in by_model:
        mapping = mappings.get(model) or {}
        price = pricing.by_id(mapping["openrouter_id"], cache) if mapping.get("openrouter_id") else None
        if price is None and cache:
            best, score = pricing.match(model, cache)
            price = best if (best is not None and score >= _AUTO_MATCH_MIN) else None
        price_by_model[model] = price
    for ev in events:
        price = price_by_model.get(ev["model"])
        if price is None:
            continue
        cost = int(ev["prompt_tokens"] or 0) * float(price.get("prompt_usd") or 0.0) + \
            int(ev["completion_tokens"] or 0) * float(price.get("completion_usd") or 0.0)
        day = datetime.fromtimestamp(ev["ts"] / 1000).strftime("%Y-%m-%d")
        if kind_by_model.get(ev["model"]) == "remote":
            daily[day]["spent_usd"] += cost
        else:
            daily[day]["saved_usd"] += cost

    models_sorted = sorted(by_model.values(), key=lambda a: -a["total_tokens"])
    return {
        "currency": "USD",
        "days": days,
        "saved_usd": round(saved, 6),
        "spent_usd": round(spent, 6),
        "net_usd": round(saved - spent, 6),
        "ratio": round(saved / spent, 3) if spent > 0 else None,
        "local": local,
        "remote": remote,
        "total_requests": sum(a["requests"] for a in by_model.values()),
        "total_tokens": sum(a["total_tokens"] for a in by_model.values()),
        "unmatched": unmatched,
        "by_model": models_sorted,
        "daily": [
            {"date": d, "saved_usd": round(v["saved_usd"], 6), "spent_usd": round(v["spent_usd"], 6)}
            for d, v in sorted(daily.items())
        ],
        "prices": pricing.price_status(),
    }
