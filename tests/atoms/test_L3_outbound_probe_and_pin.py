"""Unit tests for L3_protocol_bridge/outbound_probe_and_pin."""
from __future__ import annotations

import math

import pytest

from app.atoms.L3_protocol_bridge.outbound_probe_and_pin import (
    build_pinned_request_args,
    build_probe_request,
    extract_balance_vnd,
    extract_probe_models,
    prepare_pinned_target,
    resolve_balance_probe_target,
)


def test_probe_builders_and_finite_balance() -> None:
    url, hdrs = build_probe_request(
        {
            "base_url": "https://api.anthropic.com",
            "protocol": "anthropic",
            "protocol_capabilities": {"anthropic_api_version": "2024-01-01"},
        },
        "sk-ant-1",
    )
    assert url == "https://api.anthropic.com/v1/models"
    assert hdrs["anthropic-version"] == "2024-01-01"
    assert extract_probe_models({"data": [{"id": "claude-sonnet-4"}, {"id": "claude-sonnet-4"}]}) == ["claude-sonnet-4"]

    same_url, same_hdrs = resolve_balance_probe_target("https://api.example.com/v1", "/credits", hdrs)
    assert same_url == "https://api.example.com/credits"
    assert same_hdrs == hdrs
    cross_url, cross_hdrs = resolve_balance_probe_target("https://api.example.com/v1", "https://evil.example/bal", hdrs)
    assert cross_url == "https://evil.example/bal"
    assert cross_hdrs == {}

    assert extract_balance_vnd({"balance_vnd": 1234.5}) == 1234.5
    assert extract_balance_vnd({"balance": True}) is None
    assert extract_balance_vnd({"balance": math.nan}) is None
    assert extract_balance_vnd({"balance": math.inf}) is None


def test_prepare_pinned_target_and_args(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    pinned = prepare_pinned_target("http://127.0.0.1:8080/v1/chat/completions", resolve_dns=False)
    url, hdrs, ext = build_pinned_request_args(pinned, {"Authorization": "Bearer k"}, pin_dns_ip=True)
    assert url == "http://127.0.0.1:8080/v1/chat/completions"
    assert hdrs["Authorization"] == "Bearer k"
    assert ext is None


def test_m7_r2_bug9_and_imp6_sync_pinning_timeout_and_byte_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    import socket

    import httpx

    from app.atoms.L3_protocol_bridge.outbound_probe_and_pin import probe_target_sync, validate_probe_timeout

    for bad_t in (0, -1.0, float("inf"), float("nan"), 300.1, True, "10"):
        with pytest.raises(ValueError):
            validate_probe_timeout(bad_t)

    # Sync httpx.Client with default HTTPTransport gets DNS-pinned URL + Host + sni_hostname
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])
    pinned_ext = prepare_pinned_target("https://api.example.com/v1/models", resolve_dns=True)
    with httpx.Client(transport=httpx.HTTPTransport()) as real_sync_client:
        p_url, p_hdrs, p_ext = build_pinned_request_args(pinned_ext, {}, http_client=real_sync_client)
        assert p_url == "https://93.184.216.34/v1/models"
        assert p_hdrs["Host"] == "api.example.com"
        assert p_ext == {"sni_hostname": "api.example.com"}

    # probe_target_sync enforces max_bytes cap and redacts before slicing
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda *a, **kw: real_client(**{**kw, "transport": httpx.MockTransport(lambda _r: httpx.Response(200, content=b"x" * 100))}),
    )
    with pytest.raises(ValueError, match="byte limit"):
        probe_target_sync("https://api.example.com/v1/models", {}, 5.0, "sec", max_bytes=10)

    boundary_secret = "opaque-boundary-secret-xyz"
    err_text = ("a" * 290) + boundary_secret + ("b" * 20)
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda *a, **kw: real_client(**{**kw, "transport": httpx.MockTransport(lambda _r: httpx.Response(401, text=err_text))}),
    )
    with pytest.raises(httpx.HTTPStatusError) as exc_info:
        probe_target_sync("https://api.example.com/v1/models", {}, 5.0, boundary_secret)
    assert boundary_secret not in str(exc_info.value)


def test_bug09_pinned_https_sets_connection_close_to_prevent_sni_pool_coalescing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import socket

    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "0")
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("104.16.1.1", port))],
    )
    pinned_a = prepare_pinned_target("https://a.example.com/v1/chat/completions", resolve_dns=True)
    pinned_b = prepare_pinned_target("https://b.example.com/v1/chat/completions", resolve_dns=True)

    url_a, hdrs_a, ext_a = build_pinned_request_args(
        pinned_a, {"connection": "keep-alive", "Host": "stale"}, pin_dns_ip=True
    )
    url_b, hdrs_b, ext_b = build_pinned_request_args(pinned_b, {}, pin_dns_ip=True)
    assert url_a == "https://104.16.1.1/v1/chat/completions" and url_b == "https://104.16.1.1/v1/chat/completions"
    assert hdrs_a["Host"] == "a.example.com" and hdrs_b["Host"] == "b.example.com"
    assert ext_a == {"sni_hostname": "a.example.com"} and ext_b == {"sni_hostname": "b.example.com"}
    assert hdrs_a.get("Connection") == "close" and "connection" not in hdrs_a
    assert hdrs_b.get("Connection") == "close"

    # Non-pinned HTTPS does not force Connection: close
    _, unpinned_hdrs, unpinned_ext = build_pinned_request_args(pinned_a, {"Connection": "keep-alive"}, pin_dns_ip=False)
    assert unpinned_hdrs["Connection"] == "keep-alive" and unpinned_ext is None


def test_build_probe_request_strips_full_endpoint_paths() -> None:
    cases = [
        ("https://api.openai.com/v1/chat/completions", "openai", "https://api.openai.com/v1/models"),
        ("https://open.bigmodel.cn/api/paas/v4/chat/completions", "openai", "https://open.bigmodel.cn/api/paas/v4/models"),
        ("https://api.anthropic.com/v1/messages", "anthropic", "https://api.anthropic.com/v1/models"),
        ("https://api.openai.com/v1/responses", "openai_responses", "https://api.openai.com/v1/models"),
        (
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-pro:generateContent",
            "gemini_v1beta",
            "https://generativelanguage.googleapis.com/v1beta/models",
        ),
        ("https://gw.example.com/models/v1beta", "gemini_v1beta", "https://gw.example.com/models/v1beta/models"),
    ]
    for base_url, proto, expected in cases:
        url, _ = build_probe_request({"base_url": base_url, "protocol": proto, "auth_mode": "api_key"}, "sk-test")
        assert url == expected


def test_build_probe_request_injects_ua_and_sanitized_headers() -> None:
    prov = {
        "base_url": "https://api.example-relay.invalid",
        "protocol": "openai",
        "auth_mode": "api_key",
        "extra": {
            "ua_mode": "passthrough",
            "user_agent": "  HermesAgent/1.0  ",
            "headers": {"X-Legacy": "1", "User-Agent": "LegacyHeader/0.1"},
            "extra_headers": {
                "X-Custom": "ok",
                "Authorization": "Bearer rogue",
                "Host": "evil.example",
                "X-Bad": "bad\ncrlf",
            },
        },
    }
    url, hdrs = build_probe_request(prov, "sk-real-secret")
    assert url == "https://api.example-relay.invalid/v1/models"
    assert hdrs["User-Agent"] == "HermesAgent/1.0"
    assert hdrs["X-Legacy"] == "1"
    assert hdrs["X-Custom"] == "ok"
    assert hdrs["Authorization"] == "Bearer sk-real-secret"
    assert "Host" not in hdrs and "X-Bad" not in hdrs

    same_url, same_hdrs = resolve_balance_probe_target("https://api.example-relay.invalid/v1", "/v1/dashboard/billing", hdrs)
    assert same_url == "https://api.example-relay.invalid/v1/dashboard/billing"
    assert same_hdrs["User-Agent"] == "HermesAgent/1.0"
    _, cross_hdrs = resolve_balance_probe_target("https://api.example-relay.invalid/v1", "https://other.example/bal", hdrs)
    assert cross_hdrs == {}
