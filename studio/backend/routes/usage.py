# SPDX-License-Identifier: AGPL-3.0-only
# Copyright 2026-present the Unsloth AI Inc. team. All rights reserved.
# UnslothPlus: usage savings/spend endpoints (OpenRouter-priced).

from __future__ import annotations

import asyncio
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from auth.authentication import get_current_subject
from core.usage import pricing, service
from loggers import get_logger
from storage import usage_db
from utils.utils import log_and_http_error

router = APIRouter()
logger = get_logger(__name__)


class MappingUpdate(BaseModel):
    model: str
    openrouter_id: Optional[str] = None
    kind: Optional[str] = None


@router.get("/summary")
async def get_usage_summary(
    days: int = Query(30, ge=1, le=365),
    current_subject: str = Depends(get_current_subject),
) -> dict[str, Any]:
    """Totals + per-model breakdown + daily series for the last N days (USD)."""
    try:
        return await asyncio.to_thread(service.summary, days)
    except Exception as exc:
        raise log_and_http_error(exc, 500, "Failed to compute usage summary", log=logger) from exc


@router.get("/mappings")
async def get_usage_mappings(
    current_subject: str = Depends(get_current_subject),
) -> dict[str, Any]:
    try:
        mappings = await asyncio.to_thread(usage_db.list_mappings)
        summary = await asyncio.to_thread(service.summary, 30)
        return {"mappings": mappings, "unmatched": summary.get("unmatched") or []}
    except Exception as exc:
        raise log_and_http_error(exc, 500, "Failed to load usage mappings", log=logger) from exc


@router.put("/mappings")
async def put_usage_mapping(
    body: MappingUpdate,
    current_subject: str = Depends(get_current_subject),
) -> dict[str, Any]:
    try:
        kind = body.kind if body.kind in ("local", "remote", None) else None
        return await asyncio.to_thread(
            usage_db.set_mapping, body.model, body.openrouter_id or None, kind
        )
    except Exception as exc:
        raise log_and_http_error(exc, 500, "Failed to save usage mapping", log=logger) from exc


@router.get("/prices")
async def get_usage_prices(
    current_subject: str = Depends(get_current_subject),
) -> dict[str, Any]:
    return pricing.price_status()


@router.post("/prices/refresh")
async def refresh_usage_prices(
    current_subject: str = Depends(get_current_subject),
) -> dict[str, Any]:
    try:
        cache = await asyncio.to_thread(pricing.fetch_prices)
        return {"count": len(cache.get("models") or []), "fetched_at": cache.get("fetched_at")}
    except Exception as exc:
        raise log_and_http_error(exc, 502, "OpenRouter price fetch failed", log=logger) from exc


@router.get("/openrouter-models")
async def search_openrouter_models(
    q: str = Query("", max_length=128),
    limit: int = Query(25, ge=1, le=100),
    current_subject: str = Depends(get_current_subject),
) -> dict[str, Any]:
    try:
        hits = await asyncio.to_thread(pricing.search, q, limit)
        return {"models": hits}
    except Exception as exc:
        raise log_and_http_error(exc, 500, "Failed to search OpenRouter models", log=logger) from exc
