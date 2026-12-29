# SPDX-License-Identifier: AGPL-3.0-only
# Copyright 2026-present the Unsloth AI Inc. team. All rights reserved.
# UnslothPlus: OpenRouter price list cache + model matching for usage savings/spend.

from __future__ import annotations

import json
import logging
import re
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
_REFRESH_TTL_SECONDS = 24 * 3600
_lock = threading.Lock()


def _cache_path() -> Path:
    from utils.paths import studio_db_path

    return studio_db_path().parent / "openrouter-prices.json"


def _parse_price(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _load_cache() -> Optional[dict[str, Any]]:
    try:
        data = json.loads(_cache_path().read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("models"), list):
            return data
    except (OSError, ValueError):
        pass
    return None


def fetch_prices(timeout: float = 30.0) -> dict[str, Any]:
    """Fetch the OpenRouter model list (public, no key) and cache it. Returns the cache dict."""
    req = urllib.request.Request(
        OPENROUTER_MODELS_URL,
        headers={"User-Agent": "UnslothPlus/1.0 (usage pricing)", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    models = []
    for entry in payload.get("data") or []:
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        pricing = entry.get("pricing") or {}
        models.append(
            {
                "id": str(entry["id"]),
                "name": str(entry.get("name") or entry["id"]),
                "prompt_usd": _parse_price(pricing.get("prompt")),
                "completion_usd": _parse_price(pricing.get("completion")),
                "context_length": entry.get("context_length"),
            }
        )
    cache = {"fetched_at": int(time.time()), "models": models}
    try:
        path = _cache_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(cache), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        logger.warning("usage pricing: could not write cache", exc_info=True)
    return cache


def ensure_prices(force: bool = False) -> Optional[dict[str, Any]]:
    """Cached price list, refreshed when stale (or forced). None when unavailable."""
    with _lock:
        cache = _load_cache()
        fresh = cache is not None and (time.time() - int(cache.get("fetched_at") or 0)) < _REFRESH_TTL_SECONDS
        if fresh and not force:
            return cache
        try:
            return fetch_prices()
        except Exception:  # noqa: BLE001 - pricing must never break inference/usage reads
            logger.warning("usage pricing: OpenRouter fetch failed", exc_info=True)
            return cache


def price_status() -> dict[str, Any]:
    cache = _load_cache()
    if not cache:
        return {"cached": False, "count": 0, "fetched_at": None, "stale": True}
    age = time.time() - int(cache.get("fetched_at") or 0)
    return {
        "cached": True,
        "count": len(cache.get("models") or []),
        "fetched_at": cache.get("fetched_at"),
        "stale": age >= _REFRESH_TTL_SECONDS,
    }


_SIZE_TOKEN = re.compile(r"\d+(?:\.\d+)?b$")


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    out = set()
    for w in words:
        if w in {"the", "a", "an", "model", "instruct", "chat"}:
            continue
        out.add(w)
    return out


def normalize(text: str) -> str:
    name = str(text or "").lower().strip()
    if "/" in name:
        name = name.rsplit("/", 1)[-1]
    name = re.sub(r":.*$", "", name)  # :free and friends
    name = re.sub(r"[-_ ]?(gguf|instruct|chat)$", "", name)
    return re.sub(r"[^a-z0-9]+", " ", name).strip()


def score_match(model: str, entry: dict[str, Any]) -> float:
    """0..1 similarity between a recorded model name and an OpenRouter entry."""
    target = normalize(model)
    if not target:
        return 0.0
    cand_id = normalize(entry.get("id") or "")
    cand_name = normalize(entry.get("name") or "")
    if target == cand_id or target == cand_name:
        return 1.0
    tt = _tokens(target)
    best = 0.0
    for cand in (cand_id, cand_name):
        ct = _tokens(cand)
        if not tt or not ct:
            continue
        inter = len(tt & ct)
        union = len(tt | ct)
        jac = inter / union if union else 0.0
        # containment bonus: candidate tokens mostly inside the target (e.g. size suffixes dropped)
        containment = inter / min(len(tt), len(ct)) if min(len(tt), len(ct)) else 0.0
        best = max(best, 0.6 * jac + 0.4 * containment)
    return best


def match(model: str, cache: Optional[dict[str, Any]] = None) -> tuple[Optional[dict[str, Any]], float]:
    cache = cache if cache is not None else ensure_prices()
    if not cache:
        return None, 0.0
    best: Optional[dict[str, Any]] = None
    best_score = 0.0
    for entry in cache.get("models") or []:
        s = score_match(model, entry)
        if s > best_score:
            best, best_score = entry, s
    return best, best_score


def suggestions(model: str, cache: Optional[dict[str, Any]] = None, limit: int = 3) -> list[dict[str, Any]]:
    cache = cache if cache is not None else ensure_prices()
    if not cache:
        return []
    scored = []
    for entry in cache.get("models") or []:
        s = score_match(model, entry)
        if s > 0.25:
            scored.append((s, entry))
    scored.sort(key=lambda kv: -kv[0])
    return [
        {"id": e["id"], "name": e["name"], "score": round(s, 3),
         "prompt_usd": e.get("prompt_usd", 0.0), "completion_usd": e.get("completion_usd", 0.0)}
        for s, e in scored[:limit]
    ]


def search(query: str, limit: int = 25) -> list[dict[str, Any]]:
    cache = ensure_prices()
    if not cache:
        return []
    q = (query or "").lower()
    models = cache.get("models") or []
    if not q:
        return models[:limit]
    hits = [m for m in models if q in m["id"].lower() or q in m["name"].lower()]
    return hits[:limit]


def by_id(openrouter_id: str, cache: Optional[dict[str, Any]] = None) -> Optional[dict[str, Any]]:
    cache = cache if cache is not None else ensure_prices()
    if not cache:
        return None
    for entry in cache.get("models") or []:
        if entry.get("id") == openrouter_id:
            return entry
    return None
