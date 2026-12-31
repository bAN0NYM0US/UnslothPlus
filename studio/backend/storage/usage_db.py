# SPDX-License-Identifier: AGPL-3.0-only
# Copyright 2026-present the Unsloth AI Inc. team. All rights reserved.
# UnslothPlus: unified local+remote usage events (tokens per model) and manual
# OpenRouter price mappings for the Usage savings/spend indicators.

from __future__ import annotations

import logging
import time
from typing import Any, Optional

from storage.studio_db import get_connection

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS usage_events (
    id TEXT PRIMARY KEY,
    ts INTEGER NOT NULL,
    model TEXT NOT NULL,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    endpoint TEXT NOT NULL DEFAULT '',
    via_api_key INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT '',
    via_provider INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS usage_events_ts ON usage_events(ts);
CREATE INDEX IF NOT EXISTS usage_events_model ON usage_events(model);
CREATE TABLE IF NOT EXISTS usage_mappings (
    model TEXT PRIMARY KEY,
    openrouter_id TEXT,
    kind TEXT,
    updated_at INTEGER NOT NULL
);
"""


def _connect():
    conn = get_connection(busy_timeout_seconds=5.0)
    conn.executescript(_SCHEMA)
    # UnslothPlus: older installs created the table without via_provider.
    try:
        conn.execute("ALTER TABLE usage_events ADD COLUMN via_provider INTEGER NOT NULL DEFAULT 0")
        conn.commit()
    except Exception:  # noqa: BLE001 -- column already exists
        pass
    return conn


def record_event(
    *,
    event_id: str,
    ts_ms: int,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    endpoint: str = "",
    via_api_key: bool = False,
    status: str = "",
    via_provider: bool = False,
) -> bool:
    if not event_id or not model:
        return False
    conn = _connect()
    try:
        cur = conn.execute(
            "INSERT OR IGNORE INTO usage_events "
            "(id, ts, model, prompt_tokens, completion_tokens, total_tokens, endpoint, via_api_key, status, via_provider) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                event_id,
                int(ts_ms),
                model[:512],
                max(0, int(prompt_tokens or 0)),
                max(0, int(completion_tokens or 0)),
                max(0, int(total_tokens or 0)),
                (endpoint or "")[:256],
                1 if via_api_key else 0,
                (status or "")[:64],
                1 if via_provider else 0,
            ),
        )
        conn.commit()
        return cur.rowcount == 1
    finally:
        conn.close()


def list_events_since(since_ms: int) -> list[dict[str, Any]]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT ts, model, prompt_tokens, completion_tokens, total_tokens, via_provider "
            "FROM usage_events WHERE ts >= ? ORDER BY ts",
            (int(since_ms),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_mapping(model: str) -> Optional[dict[str, Any]]:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT model, openrouter_id, kind, updated_at FROM usage_mappings WHERE model = ?",
            (model,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_mappings() -> list[dict[str, Any]]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT model, openrouter_id, kind, updated_at FROM usage_mappings ORDER BY model"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def set_mapping(model: str, openrouter_id: Optional[str], kind: Optional[str]) -> dict[str, Any]:
    now = int(time.time() * 1000)
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO usage_mappings (model, openrouter_id, kind, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(model) DO UPDATE SET openrouter_id = excluded.openrouter_id, "
            "kind = excluded.kind, updated_at = excluded.updated_at",
            (model[:512], openrouter_id, kind, now),
        )
        conn.commit()
    finally:
        conn.close()
    return {"model": model, "openrouter_id": openrouter_id, "kind": kind, "updated_at": now}
