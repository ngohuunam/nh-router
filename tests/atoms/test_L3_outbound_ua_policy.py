"""Unit tests for L3_protocol_bridge/outbound_ua_policy."""
from __future__ import annotations

from types import SimpleNamespace

import httpx
from starlette.datastructures import Headers

from app.atoms.L3_protocol_bridge.outbound_ua_policy import (
    AUTH_HEADER_KEYS,
    HDR_TOKEN_RE,
    RAW_SDK_UA_SUBSTRINGS,
    STRIP_OUTBOUND_HDRS,
    UA_MODES,
    build_attempt_base_headers,
    extract_inbound_user_agent,
    extract_provider_headers,
    extract_provider_ua_config,
    is_clean_ascii,
    is_raw_sdk_user_agent,
    resolve_effective_ua_policy,
    resolve_outbound_ua,
    resolve_probe_user_agent,
    sanitize_custom_headers,
    set_header_ci,
)


def test_constants_and_ascii_and_ci_header_merge() -> None:
    assert UA_MODES == ("passthrough", "fallback", "override")
    assert RAW_SDK_UA_SUBSTRINGS == (
        "python-httpx",
        "openai/python",
        "openai-python",
        "python-requests",
        "curl",
        "axios",
        "node-fetch",
        "go-http-client",
        "undici",
        "aiohttp",
    )
    assert "authorization" in AUTH_HEADER_KEYS
    assert "host" in STRIP_OUTBOUND_HDRS and "user-agent" not in STRIP_OUTBOUND_HDRS
    assert HDR_TOKEN_RE.fullmatch("X-Custom_Header.1")
    assert is_clean_ascii("HermesAgent/1.0") is True
    assert is_clean_ascii("bad\r\n") is False
    assert is_clean_ascii("café") is False

    merged: dict[str, str] = {}
    keys: dict[str, str] = {}
    set_header_ci(merged, keys, "User-Agent", "First/1.0")
    set_header_ci(merged, keys, "user-agent", "Second/2.0")
    set_header_ci(merged, keys, "Anthropic-Beta", "beta-a, beta-b")
    set_header_ci(merged, keys, "anthropic-beta", "beta-b, beta-c")
    assert merged == {"user-agent": "Second/2.0", "anthropic-beta": "beta-a,beta-b,beta-c"}


def test_sanitize_custom_headers_and_extract_provider_headers() -> None:
    cleaned = sanitize_custom_headers(
        {
            " Authorization ": "Bearer leak",
            "x-api-key": "sk-leak",
            "Host": "evil.example",
            "Connection": "keep-alive",
            "X Bad": "1",
            "X-Ctl": "ok\x00bad",
            "X-NonAscii": "v\u2603",
            "X-None": None,
            "  User-Agent  ": "  CustomBot/1.0  ",
            "X-Keep": "val-1",
            "x-keep": "val-2",
        }
    )
    assert cleaned == {"User-Agent": "CustomBot/1.0", "x-keep": "val-2"}
    assert sanitize_custom_headers({"User-Agent": "Bot/1", "X-Ok": "1"}, strip_user_agent=True) == {"X-Ok": "1"}
    assert sanitize_custom_headers({"User-Agent": "   "}) == {}
    assert sanitize_custom_headers(None) == {}

    prov = SimpleNamespace(
        extra={
            "headers": {"X-From-Legacy": "1", "X-Conflict": "legacy", "Anthropic-Beta": "b1"},
            "extra_headers": {"X-Conflict": "canonical", "Anthropic-Beta": "b2", "Authorization": "Bearer secret"},
        }
    )
    assert extract_provider_headers(prov) == {
        "X-From-Legacy": "1",
        "X-Conflict": "canonical",
        "Anthropic-Beta": "b2,b1",
    }


def test_raw_sdk_detection_and_inbound_ua_extraction() -> None:
    for sdk_ua in (
        "python-httpx/0.27.2",
        "OpenAI/Python 1.55.0",
        "openai-python/1.0",
        "python-requests/2.32.3",
        "curl/8.4.0",
        "axios/1.7.2",
        "node-fetch/3.3.2",
        "Go-http-client/2.0",
        "undici",
        "Python/3.12 aiohttp/3.9.5",
    ):
        assert is_raw_sdk_user_agent(sdk_ua) is True

    for coding_ua in ("HermesAgent/1.0", "codex_cli_rs/0.39.0", "claude-cli/1.0.2", "Cursor/0.45.0", "", None):
        assert is_raw_sdk_user_agent(coding_ua) is False

    hdrs = httpx.Headers([("user-agent", "First/1.0"), ("User-Agent", "  ClaudeCode/2.1  "), ("User-Agent", "bad\ncrlf")])
    assert extract_inbound_user_agent(hdrs) == "ClaudeCode/2.1"
    st_hdrs = Headers(raw=[(b"user-agent", "café".encode("utf-8")), (b"user-agent", b"Cursor/1.0")])
    assert extract_inbound_user_agent(st_hdrs) == "Cursor/1.0"
    assert extract_inbound_user_agent(None) == ""


def test_resolve_outbound_ua_3_modes_and_provider_config() -> None:
    # passthrough: keep inbound, fallback to configured when inbound absent
    assert resolve_outbound_ua("passthrough", "CfgUA/1.0", "python-httpx/0.27") == "python-httpx/0.27"
    assert resolve_outbound_ua("passthrough", "CfgUA/1.0", "") == "CfgUA/1.0"
    assert resolve_outbound_ua("invalid-mode", "CfgUA/1.0", "Client/1") == "Client/1"

    # fallback: keep coding client UA, replace empty or raw SDK UA with configured
    assert resolve_outbound_ua("fallback", "HermesAgent/1.0", "Cursor/0.45") == "Cursor/0.45"
    assert resolve_outbound_ua("fallback", "HermesAgent/1.0", "python-httpx/0.27") == "HermesAgent/1.0"
    assert resolve_outbound_ua("fallback", "HermesAgent/1.0", "") == "HermesAgent/1.0"
    assert resolve_outbound_ua("fallback", "", "curl/8.0") == "curl/8.0"

    # override: always configured when non-empty; falls back to inbound if configured empty
    assert resolve_outbound_ua("override", "codex_cli_rs/0.39.0", "ClaudeCode/2.1") == "codex_cli_rs/0.39.0"
    assert resolve_outbound_ua("override", "", "ClaudeCode/2.1") == "ClaudeCode/2.1"

    assert extract_provider_ua_config({"extra": {"ua_mode": " FALLBACK ", "user_agent": "  Bot/1  "}}) == ("fallback", "Bot/1")
    assert extract_provider_ua_config({"extra": {"ua_mode": "bad", "user_agent": "bad\nua"}}) == ("passthrough", "")
    assert resolve_probe_user_agent({"extra": {"ua_mode": "passthrough", "user_agent": "  ProbeBot/1.0  "}}) == "ProbeBot/1.0"
    assert resolve_probe_user_agent({"extra": {"user_agent": "non-ascii-café"}}) == ""


def test_resolve_effective_ua_and_build_attempt_base_headers_precedence() -> None:
    prov = {
        "extra": {
            "ua_mode": "fallback",
            "user_agent": "ProvUA/1.0",
            "headers": {"X-Trace": "legacy", "X-Prov": "1"},
            "extra_headers": {"X-Trace": "prov-canonical", "User-Agent": "LegacyHeaderUA/0.1", "Anthropic-Beta": "b1"},
        }
    }
    assert (
        resolve_effective_ua_policy(
            provider=prov,
            inbound_headers={"User-Agent": "python-httpx/0.27"},
        )
        == "ProvUA/1.0"
    )
    assert (
        resolve_effective_ua_policy(
            provider=prov,
            hook_ua_mode="override",
            hook_user_agent="HookUA/2.0",
            inbound_headers={"User-Agent": "ClaudeCode/2.1"},
        )
        == "HookUA/2.0"
    )
    # Hook setting only ua_mode="override" reuses provider's configured user_agent
    assert (
        resolve_effective_ua_policy(
            provider=prov,
            hook_ua_mode="override",
            inbound_headers={"User-Agent": "ClaudeCode/2.1"},
        )
        == "ProvUA/1.0"
    )

    base = build_attempt_base_headers(
        provider=prov,
        auth_headers={"Authorization": "Bearer sk-real"},
        extra_base_headers={"X-Extra": "e1", "Anthropic-Beta": "b2"},
        inbound_headers={"User-Agent": "ClaudeCode/2.1"},
        hook_ua_mode="override",
        hook_user_agent="HookUA/2.0",
        hook_headers={"X-Trace": "hook-override", "Authorization": "Bearer rogue", "Anthropic-Beta": "b3"},
    )
    assert base["User-Agent"] == "HookUA/2.0"
    assert base["X-Prov"] == "1"
    assert base["X-Trace"] == "hook-override"
    assert base["X-Extra"] == "e1"
    assert base["Authorization"] == "Bearer sk-real"
    assert base["Anthropic-Beta"] == "b1,b3,b2"
