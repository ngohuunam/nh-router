"""[ATOM] L3_protocol_bridge/codex_quota_client — Live ChatGPT /backend-api/wham/usage and Codex /models fetcher with 60s cache
Layer: L3_protocol_bridge
CLI: nhctl oauth chatgpt | Tool: none
Tx: none | Inputs: OAuth credentials, force flag -> Outputs: normalized quota windows and Codex models
"""
from __future__ import annotations

import threading
import time
from collections.abc import Mapping
from typing import Any

import httpx

from app.atoms.L3_protocol_bridge.codex_oauth_flow import CODEX_USER_AGENT

CODEX_USAGE_URL = "https://chatgpt.com/backend-api/wham/usage"
CODEX_MODELS_URL = "https://chatgpt.com/backend-api/codex/models?client_version=0.167.1"
_TTL_S = 60.0
_CACHE_LOCK = threading.Lock()
_USAGE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_MODELS_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}


def clear_codex_quota_cache() -> None:
    with _CACHE_LOCK:
        _USAGE_CACHE.clear()
        _MODELS_CACHE.clear()


def _headers(access_token: str, account_id: str) -> dict[str, str]:
    hdrs = {
        "Authorization": f"Bearer {access_token}",
        "User-Agent": CODEX_USER_AGENT,
        "Accept": "application/json",
    }
    if account_id.strip():
        hdrs["ChatGPT-Account-ID"] = account_id.strip()
    return hdrs


def _norm_window(win: Any) -> dict[str, Any] | None:
    if not isinstance(win, Mapping):
        return None
    return {
        "used_percent": float(win.get("used_percent") or 0.0),
        "limit_window_seconds": int(win.get("limit_window_seconds") or 0),
        "reset_after_seconds": int(win.get("reset_after_seconds") or 0),
        "reset_at": float(win.get("reset_at") or 0.0),
    }


def _norm_usage(raw: Mapping[str, Any]) -> dict[str, Any]:
    rl = raw.get("rate_limit")
    rl_map = rl if isinstance(rl, Mapping) else {}
    cred = raw.get("credits")
    cred_map = cred if isinstance(cred, Mapping) else {}
    return {
        "plan_type": str(raw.get("plan_type") or ""),
        "allowed": bool(rl_map.get("allowed", True)),
        "limit_reached": bool(rl_map.get("limit_reached", False)),
        "primary_window": _norm_window(rl_map.get("primary_window")),
        "secondary_window": _norm_window(rl_map.get("secondary_window")),
        "credits": {
            "has_credits": bool(cred_map.get("has_credits", False)),
            "unlimited": bool(cred_map.get("unlimited", False)),
            "balance": cred_map.get("balance"),
        },
    }


def fetch_codex_usage(
    access_token: str, account_id: str = "", *, cache_key: str = "", force: bool = False,
    http_client: httpx.Client | None = None, now: float | None = None,
) -> dict[str, Any]:
    ts = float(now if now is not None else time.time())
    ck = cache_key or account_id or access_token[:16]
    if not force:
        with _CACHE_LOCK:
            hit = _USAGE_CACHE.get(ck)
            if hit is not None and (ts - hit[0]) < _TTL_S:
                return dict(hit[1])
    own = http_client is None
    cli = http_client or httpx.Client(timeout=15.0)
    try:
        resp = cli.get(CODEX_USAGE_URL, headers=_headers(access_token, account_id))
        resp.raise_for_status()
        raw = resp.json()
        norm = _norm_usage(raw if isinstance(raw, Mapping) else {})
    finally:
        if own:
            cli.close()
    with _CACHE_LOCK:
        _USAGE_CACHE[ck] = (ts, norm)
    return dict(norm)


def fetch_codex_models(
    access_token: str, account_id: str = "", *, cache_key: str = "", force: bool = False,
    http_client: httpx.Client | None = None, now: float | None = None,
) -> list[dict[str, Any]]:
    ts = float(now if now is not None else time.time())
    ck = cache_key or account_id or access_token[:16]
    if not force:
        with _CACHE_LOCK:
            hit = _MODELS_CACHE.get(ck)
            if hit is not None and (ts - hit[0]) < _TTL_S:
                return [dict(m) for m in hit[1]]
    own = http_client is None
    cli = http_client or httpx.Client(timeout=15.0)
    try:
        resp = cli.get(CODEX_MODELS_URL, headers=_headers(access_token, account_id))
        resp.raise_for_status()
        raw = resp.json()
    finally:
        if own:
            cli.close()
    items = raw.get("models") if isinstance(raw, Mapping) else (raw if isinstance(raw, list) else [])
    norm: list[dict[str, Any]] = []
    for item in items or ():
        if not isinstance(item, Mapping):
            continue
        slug = str(item.get("slug") or item.get("id") or "").strip()
        if not slug:
            continue
        norm.append({
            "slug": slug,
            "display_name": str(item.get("display_name") or slug),
            "context_window": int(item.get("context_window") or item.get("input_token_limit") or 200000),
            "supported_reasoning_levels": list(item.get("supported_reasoning_levels") or []),
            "default_reasoning_level": str(item.get("default_reasoning_level") or ""),
        })
    with _CACHE_LOCK:
        _MODELS_CACHE[ck] = (ts, norm)
    return [dict(m) for m in norm]
