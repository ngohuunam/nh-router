"""Unit tests for L3_protocol_bridge/stream_sse_consumer."""
from __future__ import annotations

import asyncio

import httpx
from protocol_bridge import translate_request

from app.atoms.L2_domain.capability_and_gate import GateResult
from app.atoms.L3_protocol_bridge.bridge_capability_resolver import (
    resolve_client_capabilities,
    resolve_leg_capabilities,
)
from app.atoms.L3_protocol_bridge.stream_sse_consumer import (
    _PrimedStreamIter,
    consume_upstream_stream,
    translate_non_stream_response,
)
from app.atoms.L3_protocol_bridge.upstream_exec_types import OpenUpstreamStream


def test_translate_non_stream_response_and_primed_iter() -> None:
    prov = {"id": "p1", "protocol": "openai"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    rb = resolve_leg_capabilities(prov, leg)
    ccaps = resolve_client_capabilities("openai")
    raw = {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "model": "gpt-5",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "hi"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
    }
    out, usage, warns = translate_non_stream_response(
        raw,
        up_proto="openai",
        src_proto="openai",
        target_model="gpt-5",
        issuer_id="l1:c1",
        session_id="s1",
        sidecar=None,
        unalias_tools=None,
        dst_caps=rb.capabilities,
        client_caps=ccaps,
    )
    assert out["choices"][0]["message"]["content"] == "hi"
    assert usage.input_tokens == 5
    assert isinstance(warns, list)

    async def _iter() -> list[bytes]:
        async def _gen():
            yield b"second"

        it = _PrimedStreamIter(b"first", _gen())
        res = [chunk async for chunk in it]
        await it.aclose()
        return res

    assert asyncio.run(_iter()) == [b"first", b"second"]


def test_consume_upstream_stream_truncated_returns_502() -> None:
    prov = {"id": "p1", "protocol": "openai"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    rb = resolve_leg_capabilities(prov, leg)
    tx = translate_request(
        {"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        "openai",
        "openai",
        target_model="gpt-5",
        issuer_id="l1:c1",
        session_id="s1",
    )
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    # Missing [DONE] / finish_reason -> truncated stream
    resp = httpx.Response(200, content=b'data: {"id":"1","choices":[{"index":0,"delta":{"content":"hi"}}]}\n\n', request=req)
    os_obj = OpenUpstreamStream(
        response=resp,
        leg=leg,
        provider=prov,
        cred={"id": "c1"},
        gate=GateResult(True),
        resolved_bridge=rb,
        effective_tx=tx,
        issuer_id="l1:c1",
        attempts=(),
        known_secrets=(),
    )
    res = asyncio.run(
        consume_upstream_stream(
            os_obj,
            src_proto="openai",
            session_id="s1",
            sidecar=None,
            client_caps=resolve_client_capabilities("openai"),
            bridge_to_json=False,
        )
    )
    assert res.ok is False
    assert res.status_code == 502


def test_consume_upstream_stream_rejects_non_sse_content_type_before_parser() -> None:
    import json

    prov = {"id": "p1", "protocol": "gemini_v1beta"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gemini-2.5-flash"}
    rb = resolve_leg_capabilities(prov, leg)
    tx = translate_request(
        {"model": "gemini-2.5-flash", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        "openai",
        "gemini_v1beta",
        target_model="gemini-2.5-flash",
        issuer_id="l1:c1",
        session_id="s1",
    )
    sec = "opaque-non-sse-secret-123"
    req = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:streamGenerateContent?alt=sse")

    for hdr_ct, raw_b, expected_kind in (
        ("application/json", json.dumps([{"error": {"code": 400, "message": f"bad {sec}", "status": "INVALID_ARGUMENT"}}]).encode("utf-8"), "json_array"),
        ("text/html; charset=utf-8", f"<html>502 upstream {sec}</html>".encode("utf-8"), "text"),
    ):
        released = {"n": 0}
        resp = httpx.Response(200, headers={"content-type": hdr_ct}, content=raw_b, request=req)
        os_obj = OpenUpstreamStream(
            response=resp,
            leg=leg,
            provider=prov,
            cred={"id": "c1"},
            gate=GateResult(True),
            resolved_bridge=rb,
            effective_tx=tx,
            issuer_id="l1:c1",
            attempts=(),
            known_secrets=(sec,),
            _release_fn=lambda r=released: r.__setitem__("n", r["n"] + 1),
        )
        res = asyncio.run(
            consume_upstream_stream(
                os_obj,
                src_proto="openai",
                session_id="s1",
                sidecar=None,
                client_caps=resolve_client_capabilities("openai"),
                bridge_to_json=False,
            )
        )
        assert res.ok is False and res.status_code == 502
        assert released["n"] == 1
        assert res.warnings and res.warnings[0].code == "sse_non_sse_content_type"
        assert res.error_wire_shape is not None and res.error_wire_shape["body_kind"] == expected_kind
        assert sec not in res.error_message
        assert sec not in json.dumps([w.to_dict() for w in res.warnings])
        assert sec not in json.dumps(res.error_wire_shape)
