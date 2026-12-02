"""Unit tests for L3_protocol_bridge/codex_quota_client."""
from __future__ import annotations

import httpx

from app.atoms.L3_protocol_bridge.codex_quota_client import (
    clear_codex_quota_cache,
    fetch_codex_models,
    fetch_codex_usage,
)


def test_fetch_codex_usage_normalization_cache_and_force() -> None:
    clear_codex_quota_cache()
    calls = 0

    def _h(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={
            "plan_type": "plus",
            "rate_limit": {
                "allowed": True, "limit_reached": False,
                "primary_window": {"used_percent": 15.0 + calls, "limit_window_seconds": 18000, "reset_after_seconds": 3600, "reset_at": 2000.0},
                "secondary_window": {"used_percent": 40.0, "limit_window_seconds": 604800, "reset_after_seconds": 86400, "reset_at": 9000.0},
            },
            "credits": {"has_credits": False, "unlimited": False, "balance": None},
        })

    cli = httpx.Client(transport=httpx.MockTransport(_h))
    u1 = fetch_codex_usage("acc", "acct-1", cache_key="c1", http_client=cli, now=100.0)
    u2 = fetch_codex_usage("acc", "acct-1", cache_key="c1", http_client=cli, now=120.0)
    assert calls == 1
    assert u1 == u2 and u1["plan_type"] == "plus" and u1["primary_window"]["used_percent"] == 16.0

    u3 = fetch_codex_usage("acc", "acct-1", cache_key="c1", force=True, http_client=cli, now=120.0)
    assert calls == 2 and u3["primary_window"]["used_percent"] == 17.0


def test_fetch_codex_models_normalization_and_cache() -> None:
    clear_codex_quota_cache()
    calls = 0

    def _h(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={
            "models": [{"slug": "gpt-5-codex", "display_name": "GPT-5 Codex", "context_window": 272000, "supported_reasoning_levels": ["low", "high"], "default_reasoning_level": "medium"}]
        })

    cli = httpx.Client(transport=httpx.MockTransport(_h))
    m1 = fetch_codex_models("acc", "acct-1", cache_key="c2", http_client=cli, now=50.0)
    m2 = fetch_codex_models("acc", "acct-1", cache_key="c2", http_client=cli, now=70.0)
    assert calls == 1
    assert m1 == m2 and m1[0]["slug"] == "gpt-5-codex" and m1[0]["context_window"] == 272000
