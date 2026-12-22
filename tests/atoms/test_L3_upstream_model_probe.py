"""Unit tests for L3_protocol_bridge/upstream_model_probe."""
from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from app.atoms.L3_protocol_bridge.bridge_client_pool import BridgePoolConfig, init_bridge_pool, reset_bridge_pool
from app.atoms.L3_protocol_bridge.upstream_model_probe import (
    MODEL_CHECK_INSTRUCTIONS,
    build_model_check_payload,
    check_model_http,
    extract_model_reply,
    extract_model_sse_text,
)


def _provider(protocol: str = "openai", base_url: str = "http://127.0.0.1:9999/v1", **extra: Any) -> dict[str, Any]:
    return {
        "id": "p1",
        "name": "P",
        "protocol": protocol,
        "base_url": base_url,
        "auth_mode": "api_key",
        "protocol_capabilities": {},
        "extra": {},
        **extra,
    }


def _leg(model: str = "gpt-5") -> dict[str, Any]:
    return {"id": "l1", "provider_id": "p1", "model_id": model}


def _cred(**extra: Any) -> dict[str, Any]:
    return {"id": "c1", "leg_id": "l1", "cred_type": "api_key", "status": "active", **extra}


@pytest.fixture
def loopback_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    yield
    reset_bridge_pool(reset_sidecar=True)


def test_payload_builders_cover_protocols() -> None:
    chat = build_model_check_payload("openai", "gpt-5")
    assert chat["model"] == "gpt-5" and chat["stream"] is False
    assert chat["messages"][0] == {"role": "system", "content": MODEL_CHECK_INSTRUCTIONS}
    assert chat["messages"][1]["role"] == "user" and chat["max_tokens"] == 16
    resp = build_model_check_payload("openai_responses", "gpt-5")
    assert resp["input"] == "Reply with the single word: OK" and resp["stream"] is False
    assert resp["instructions"] == MODEL_CHECK_INSTRUCTIONS
    anth = build_model_check_payload("anthropic", "claude-sonnet-4")
    assert anth["max_tokens"] == 16 and anth["messages"][0]["role"] == "user"
    assert anth["system"] == MODEL_CHECK_INSTRUCTIONS
    gem = build_model_check_payload("gemini_v1beta", "gemini-2.5-flash")
    assert gem["contents"][0]["parts"][0]["text"]
    assert gem["systemInstruction"]["parts"][0]["text"] == MODEL_CHECK_INSTRUCTIONS
    with pytest.raises(ValueError):
        build_model_check_payload("unknown", "m")


def test_reply_extraction_covers_protocols_and_sse() -> None:
    assert extract_model_reply({"choices": [{"message": {"content": "OK"}}]}, "openai") == "OK"
    parts_msg = {"choices": [{"message": {"content": [{"type": "text", "text": "OK"}]}}]}
    assert extract_model_reply(parts_msg, "openai") == "OK"
    assert extract_model_reply({"choices": [{"text": "OK"}]}, "openai") == "OK"
    output = {"output": [{"type": "message", "content": [{"type": "output_text", "text": "OK"}]}]}
    assert extract_model_reply(output, "openai_responses") == "OK"
    assert extract_model_reply({"output_text": "OK"}, "openai_responses") == "OK"
    assert extract_model_reply({"content": [{"type": "text", "text": "OK"}]}, "anthropic") == "OK"
    gem = {"candidates": [{"content": {"parts": [{"text": "OK"}]}}]}
    assert extract_model_reply(gem, "gemini_v1beta") == "OK"
    assert extract_model_reply({"error": {"message": "x"}}, "openai") == ""
    assert extract_model_reply([], "openai") == ""
    sse = (
        'data: {"type":"response.output_text.delta","delta":"O"}\n\n'
        'data: {"type":"response.output_text.delta","delta":"K"}\n\n'
        "data: [DONE]\n"
    )
    assert extract_model_sse_text(sse) == "OK"
    completed = 'data: {"type":"response.completed","response":{"output_text":"DONE"}}\n'
    assert extract_model_sse_text(completed) == "DONE"


async def test_check_model_http_openai_posts_minimal_chat(
    monkeypatch: pytest.MonkeyPatch, loopback_env: Any
) -> None:
    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"] = str(req.url)
        seen["method"] = req.method
        seen["auth"] = req.headers.get("authorization")
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    init_bridge_pool(BridgePoolConfig(), transport=httpx.MockTransport(handler), reset_sidecar=True)
    res = await check_model_http(_provider(), _leg(), _cred(), "sk-secret-123", 5.0)
    assert res["ok"] is True and res["reply"] == "OK" and res["protocol"] == "openai"
    assert res["latency_ms"] >= 0
    assert seen["method"] == "POST" and seen["url"].endswith("/v1/chat/completions")
    assert seen["auth"] == "Bearer sk-secret-123"
    assert seen["body"]["model"] == "gpt-5" and seen["body"]["stream"] is False
    assert seen["body"]["max_tokens"] == 16


async def test_check_model_http_retries_stream_required_as_sse(
    loopback_env: Any,
) -> None:
    bodies: list[dict[str, Any]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(req.content))
        if len(bodies) == 1:
            return httpx.Response(
                400,
                json={"error": {"code": "stream_required", "message": "stream must be true"}},
            )
        body = 'data: {"choices":[{"delta":{"content":"OK"}}]}\n\ndata: [DONE]\n\n'
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    init_bridge_pool(BridgePoolConfig(), transport=httpx.MockTransport(handler), reset_sidecar=True)
    res = await check_model_http(_provider(), _leg(), _cred(), "sk-secret-123", 5.0)
    assert res["ok"] is True and res["reply"] == "OK"
    assert [body["stream"] for body in bodies] == [False, True]


async def test_batch_codex_rejects_when_wire_adapter_removes_output_cap(
    loopback_env: Any,
) -> None:
    calls = 0

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, text='data: {"type":"response.output_text.delta","delta":"OK"}\n')

    init_bridge_pool(BridgePoolConfig(), transport=httpx.MockTransport(handler), reset_sidecar=True)
    prov = _provider("openai_responses", "https://chatgpt.com/backend-api/codex")
    cred = _cred(cred_type="oauth", oauth_meta={"provider": "chatgpt_codex", "account_id": "acct-1"})
    res = await check_model_http(prov, _leg("gpt-5-codex"), cred, "tok-abc", 5.0, batch_safe=True)
    assert res["ok"] is False and res["error"].startswith("unsupported_probe:")
    assert calls == 0


async def test_http_200_json_error_envelope_with_text_does_not_pass(
    loopback_env: Any,
) -> None:
    init_bridge_pool(
        BridgePoolConfig(),
        transport=httpx.MockTransport(lambda req: httpx.Response(
            200, json={"error": {"message": "model failed"}, "choices": [{"message": {"content": "OK"}}]}
        )),
        reset_sidecar=True,
    )
    res = await check_model_http(_provider(), _leg(), _cred(), "sk-secret-123", 5.0)
    assert res["ok"] is False and res["reply"] == ""


async def test_check_model_http_anthropic_posts_messages(
    monkeypatch: pytest.MonkeyPatch, loopback_env: Any
) -> None:
    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"] = str(req.url)
        seen["key"] = req.headers.get("x-api-key")
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"content": [{"type": "text", "text": "OK"}]})

    init_bridge_pool(BridgePoolConfig(), transport=httpx.MockTransport(handler), reset_sidecar=True)
    prov = _provider("anthropic", "http://127.0.0.1:9999")
    res = await check_model_http(prov, _leg("claude-sonnet-4"), _cred(), "sk-ant-1", 5.0)
    assert res["ok"] is True and res["reply"] == "OK" and res["protocol"] == "anthropic"
    assert seen["url"].endswith("/v1/messages") and seen["key"] == "sk-ant-1"
    assert seen["body"]["max_tokens"] == 16


async def test_check_model_http_redacts_failure_and_empty_reply(
    monkeypatch: pytest.MonkeyPatch, loopback_env: Any
) -> None:
    replies = [
        httpx.Response(401, text="invalid key sk-secret-123"),
        httpx.Response(200, json={"choices": []}),
    ]
    init_bridge_pool(
        BridgePoolConfig(), transport=httpx.MockTransport(lambda req: replies.pop(0)), reset_sidecar=True
    )
    failed = await check_model_http(_provider(), _leg(), _cred(), "sk-secret-123", 5.0)
    assert failed["ok"] is False and failed["reply"] == ""
    assert "HTTP 401" in failed["error"] and "sk-secret-123" not in failed["error"]
    empty = await check_model_http(_provider(), _leg(), _cred(), "sk-secret-123", 5.0)
    assert empty["ok"] is False and "không có nội dung" in empty["error"]
    bad_timeout = await check_model_http(_provider(), _leg(), _cred(), "sk-secret-123", 0)
    assert bad_timeout["ok"] is False and "timeout" in bad_timeout["error"].lower()


async def test_check_model_http_codex_streams_sse(monkeypatch: pytest.MonkeyPatch, loopback_env: Any) -> None:
    import importlib

    mod = importlib.import_module("app.atoms.L3_protocol_bridge.upstream_model_probe.atom")

    real_prepare = mod.prepare_pinned_target
    monkeypatch.setattr(mod, "prepare_pinned_target", lambda url, resolve_dns=True: real_prepare(url, resolve_dns=False))
    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"] = str(req.url)
        seen["headers"] = dict(req.headers)
        seen["body"] = json.loads(req.content)
        body = 'data: {"type":"response.output_text.delta","delta":"OK"}\n\ndata: [DONE]\n\n'
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    init_bridge_pool(BridgePoolConfig(), transport=httpx.MockTransport(handler), reset_sidecar=True)
    prov = _provider("openai_responses", "https://chatgpt.com/backend-api/codex")
    cred = _cred(cred_type="oauth", oauth_meta={"provider": "chatgpt_codex", "account_id": "acct-1"})
    res = await check_model_http(prov, _leg("gpt-5-codex"), cred, "tok-abc", 5.0)
    assert res["ok"] is True and res["reply"] == "OK" and res["protocol"] == "openai_responses"
    assert seen["url"].endswith("/backend-api/codex/responses")
    assert seen["body"]["stream"] is True and seen["body"]["store"] is False
    assert seen["headers"].get("chatgpt-account-id") == "acct-1"
    assert seen["headers"].get("authorization") == "Bearer tok-abc"
