"""Unit tests for L4b_http/http_proxy_path_adapter."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import pytest

from app.atoms.L4b_http.http_proxy_path_adapter import AdaptiveProxyPathMiddleware, normalize_proxy_path


@pytest.mark.parametrize(
    "path",
    [
        "/v1/responses",
        "/v1/chat/completions",
        "/v1/messages",
        "/v1/models",
        "/v1/images/generations",
        "/v1/videos/generations",
        "/v1beta/models/gemini-2.5-pro:generateContent",
        "/v1beta/models/Gemini-2.5-Pro:streamGenerateContent",
        "/v1beta/models/publishers/google/models/Gemini-2.5-Pro:generateContent",
    ],
)
def test_canonical_paths_unchanged(path: str) -> None:
    assert normalize_proxy_path(path) == (path, None)


@pytest.mark.parametrize(
    ("raw_path", "expected"),
    [
        ("/responses", "/v1/responses"),
        ("/chat/completions", "/v1/chat/completions"),
        ("/messages", "/v1/messages"),
        ("/models", "/v1/models"),
        ("/images/generations", "/v1/images/generations"),
        ("/videos/generations", "/v1/videos/generations"),
        ("/responses/", "/v1/responses"),
    ],
)
def test_missing_v1_prefix_adapted(raw_path: str, expected: str) -> None:
    canonical, reason = normalize_proxy_path(raw_path)
    assert canonical == expected
    assert reason == "missing_v1_prefix"


@pytest.mark.parametrize(
    ("raw_path", "expected"),
    [
        ("/models/gemini-2.5-pro:generateContent", "/v1beta/models/gemini-2.5-pro:generateContent"),
        ("/models/Gemini-2.5-Pro:streamGenerateContent", "/v1beta/models/Gemini-2.5-Pro:streamGenerateContent"),
        ("/v1/models/gemini-2.5-pro:generateContent", "/v1beta/models/gemini-2.5-pro:generateContent"),
        ("/v1/models/Gemini-2.5-Pro:streamGenerateContent", "/v1beta/models/Gemini-2.5-Pro:streamGenerateContent"),
        (
            "/models/publishers/google/models/Gemini-2.5-Pro:generateContent",
            "/v1beta/models/publishers/google/models/Gemini-2.5-Pro:generateContent",
        ),
    ],
)
def test_gemini_missing_or_v1_prefix_adapted(raw_path: str, expected: str) -> None:
    canonical, reason = normalize_proxy_path(raw_path)
    assert canonical == expected
    assert reason == "missing_v1beta_prefix"


@pytest.mark.parametrize(
    ("raw_path", "expected"),
    [
        ("/v1/v1/responses", "/v1/responses"),
        ("/v1/v1/chat/completions", "/v1/chat/completions"),
        ("/v1/v1/models", "/v1/models"),
        ("/v1beta/v1beta/models/gemini-2.5-pro:generateContent", "/v1beta/models/gemini-2.5-pro:generateContent"),
        ("/v1/v1beta/models/Gemini-2.5-Pro:streamGenerateContent", "/v1beta/models/Gemini-2.5-Pro:streamGenerateContent"),
    ],
)
def test_duplicate_and_stacked_version_prefixes(raw_path: str, expected: str) -> None:
    canonical, reason = normalize_proxy_path(raw_path)
    assert canonical == expected
    assert reason == "duplicate_version_prefix"


@pytest.mark.parametrize(
    ("raw_path", "expected"),
    [
        ("/openai/v1/responses", "/v1/responses"),
        ("/openai/v1/chat/completions", "/v1/chat/completions"),
        ("/openai/v1/models", "/v1/models"),
        ("/openai/chat/completions", "/v1/chat/completions"),
        ("/openai/responses", "/v1/responses"),
        ("/v1beta/openai/chat/completions", "/v1/chat/completions"),
        ("/v1beta/openai/models", "/v1/models"),
        ("/anthropic/v1/messages", "/v1/messages"),
        ("/anthropic/messages", "/v1/messages"),
        ("/codex/responses", "/v1/responses"),
        ("/codex/v1/responses", "/v1/responses"),
        ("/backend-api/codex/responses", "/v1/responses"),
    ],
)
def test_vendor_compat_prefixes(raw_path: str, expected: str) -> None:
    canonical, reason = normalize_proxy_path(raw_path)
    assert canonical == expected
    assert reason == "vendor_compat_prefix"


@pytest.mark.parametrize(
    ("raw_path", "expected", "expected_reason"),
    [
        ("/v1/models/", "/v1/models", "trailing_slash"),
        ("/v1/responses/", "/v1/responses", "trailing_slash"),
        ("/v1beta/models/Gemini-2.5-Pro:generateContent/", "/v1beta/models/Gemini-2.5-Pro:generateContent", "trailing_slash"),
        ("/V1/responses/", "/v1/responses", "normalized_slashes_or_case"),
        ("/v1//chat/completions/", "/v1/chat/completions", "normalized_slashes_or_case"),
        (
            "/V1BETA/models/Gemini-2.5-Pro:generateContent/",
            "/v1beta/models/Gemini-2.5-Pro:generateContent",
            "normalized_slashes_or_case",
        ),
    ],
)
def test_trailing_slashes_duplicate_slashes_and_case(raw_path: str, expected: str, expected_reason: str) -> None:
    canonical, reason = normalize_proxy_path(raw_path)
    assert canonical == expected
    assert reason == expected_reason


@pytest.mark.parametrize(
    "path",
    [
        "",
        "responses",
        "/",
        "///",
        "/health",
        "/health/",
        "/api",
        "/api/",
        "/api/routing/state",
        "/api/v1/responses",
        "/assets/index.js",
        "/favicon.ico",
        "/favicon-32x32.png",
        "/v1/unknown",
        "/admin",
        "/foo/bar",
        "/v1/responses/extra",
        "/v1/chat/completions/extra",
        "/v1/models/gemini-2.5-pro",
        "/models/:generateContent",
        "/v1beta/models/gemini-2.5-pro:otherAction",
        "/openai/unknown",
        "/codex/unknown",
        "/v1/../responses",
        "/./responses",
    ],
)
def test_safety_boundaries_never_rewritten(path: str) -> None:
    assert normalize_proxy_path(path) == (path, None)


def test_middleware_rewrites_scope_raw_path_logs_and_adds_header(caplog: pytest.LogCaptureFixture) -> None:
    seen_scopes: list[dict[str, Any]] = []
    sent_messages: list[dict[str, Any]] = []

    async def _inner(scope: dict[str, Any], _receive: Any, send: Any) -> None:
        seen_scopes.append(scope)
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": b"{}", "more_body": False})

    async def _receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def _send(msg: dict[str, Any]) -> None:
        sent_messages.append(msg)

    mw = AdaptiveProxyPathMiddleware(_inner)

    # 1. Percent-encoded Gemini model name preserved in raw_path + query string preserved + original scope untouched
    orig_scope: dict[str, Any] = {
        "type": "http",
        "method": "POST",
        "path": "/models/Gemini/2.5 Pro:generateContent",
        "raw_path": b"/models/Gemini%2F2.5%20Pro:generateContent",
        "query_string": b"alt=sse&key=nh_test",
        "headers": [],
    }
    caplog.set_level(logging.INFO)
    asyncio.run(mw(orig_scope, _receive, _send))

    assert orig_scope["path"] == "/models/Gemini/2.5 Pro:generateContent"
    assert len(seen_scopes) == 1
    assert seen_scopes[0]["path"] == "/v1beta/models/Gemini/2.5 Pro:generateContent"
    assert seen_scopes[0]["raw_path"] == b"/v1beta/models/Gemini%2F2.5%20Pro:generateContent"
    assert seen_scopes[0]["query_string"] == b"alt=sse&key=nh_test"

    start_hdrs = {k.lower(): v for k, v in sent_messages[0]["headers"]}
    assert start_hdrs[b"x-nh-adapted-path"] == b"/models/Gemini/2.5 Pro:generateContent -> /v1beta/models/Gemini/2.5 Pro:generateContent"
    assert any(
        "Adaptive proxy path rewrite: POST /models/Gemini/2.5 Pro:generateContent -> /v1beta/models/Gemini/2.5 Pro:generateContent (missing_v1beta_prefix)"
        in rec.getMessage()
        for rec in caplog.records
    )

    # 2. Encoded colon (%3A) in raw_path falls back cleanly + control chars sanitized in response header
    seen_scopes.clear()
    sent_messages.clear()
    tricky_scope: dict[str, Any] = {
        "type": "http",
        "method": "POST",
        "path": "/models/gem\r\n-2.5:generateContent",
        "raw_path": b"/models/gem%0D%0A-2.5%3AgenerateContent",
        "headers": [],
    }
    asyncio.run(mw(tricky_scope, _receive, _send))
    assert seen_scopes[0]["path"] == "/v1beta/models/gem\r\n-2.5:generateContent"
    assert seen_scopes[0]["raw_path"] == b"/v1beta/models/gem%0D%0A-2.5:generateContent"
    hdr_val = dict(sent_messages[0]["headers"])[b"x-nh-adapted-path"]
    assert b"\r" not in hdr_val and b"\n" not in hdr_val
    assert hdr_val == b"/models/gem??-2.5:generateContent -> /v1beta/models/gem??-2.5:generateContent"


def test_middleware_canonical_non_http_and_streaming_passthrough() -> None:
    seen_scopes: list[dict[str, Any]] = []
    sent_messages: list[dict[str, Any]] = []

    async def _inner(scope: dict[str, Any], _receive: Any, send: Any) -> None:
        seen_scopes.append(scope)
        if scope["type"] == "http":
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/event-stream")]})
            await send({"type": "http.response.body", "body": b"data: 1\n\n", "more_body": True})
            await send({"type": "http.response.body", "body": b"data: 2\n\n", "more_body": False})

    async def _noop(*_a: Any, **_kw: Any) -> Any:
        return None

    async def _send(msg: dict[str, Any]) -> None:
        sent_messages.append(msg)

    mw = AdaptiveProxyPathMiddleware(_inner)

    # Canonical path: exact same scope object, zero extra header
    canonical_scope: dict[str, Any] = {"type": "http", "method": "POST", "path": "/v1/responses", "raw_path": b"/v1/responses"}
    asyncio.run(mw(canonical_scope, _noop, _send))
    assert seen_scopes[0] is canonical_scope
    assert b"x-nh-adapted-path" not in {k.lower() for k, _ in sent_messages[0]["headers"]}

    # Non-HTTP scope passed straight through
    ws_scope: dict[str, Any] = {"type": "websocket", "path": "/responses"}
    asyncio.run(mw(ws_scope, _noop, _send))
    assert seen_scopes[1] is ws_scope

    # Adapted SSE stream forwards chunks incrementally without buffering
    sent_messages.clear()
    sse_scope: dict[str, Any] = {"type": "http", "method": "POST", "path": "/responses", "raw_path": b"/responses"}
    asyncio.run(mw(sse_scope, _noop, _send))
    assert len(sent_messages) == 3
    assert dict(sent_messages[0]["headers"])[b"x-nh-adapted-path"] == b"/responses -> /v1/responses"
    assert sent_messages[1] == {"type": "http.response.body", "body": b"data: 1\n\n", "more_body": True}
    assert sent_messages[2] == {"type": "http.response.body", "body": b"data: 2\n\n", "more_body": False}


def test_antigravity_gemini_count_tokens_and_v1beta_models_paths() -> None:
    assert normalize_proxy_path("/v1beta/models") == ("/v1beta/models", None)
    assert normalize_proxy_path("/v1beta/models/gemini-2.5-pro:countTokens") == (
        "/v1beta/models/gemini-2.5-pro:countTokens", None,
    )
    assert normalize_proxy_path("/models/gpt-5-codex@high:countTokens") == (
        "/v1beta/models/gpt-5-codex@high:countTokens", "missing_v1beta_prefix",
    )
