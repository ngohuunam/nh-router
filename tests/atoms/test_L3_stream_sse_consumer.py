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


def test_bug06_consume_upstream_stream_enables_wire_trace() -> None:
    prov = {"id": "p1", "protocol": "anthropic"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "claude-sonnet-4"}
    rb = resolve_leg_capabilities(prov, leg)
    tx = translate_request(
        {"model": "claude-sonnet-4", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        "openai",
        "anthropic",
        target_model="claude-sonnet-4",
        issuer_id="l1:c1",
        session_id="s-b6",
    )
    anth_sse = (
        b'event: message_start\ndata: {"type":"message_start","message":{"id":"m1","type":"message","role":"assistant","model":"claude-sonnet-4","content":[],"usage":{"input_tokens":5,"output_tokens":0}}}\n\n'
        b'event: content_block_start\ndata: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}\n\n'
        b'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"hi"}}\n\n'
        b'event: content_block_stop\ndata: {"type":"content_block_stop","index":0}\n\n'
        b'event: message_delta\ndata: {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":2}}\n\n'
        b'event: message_stop\ndata: {"type":"message_stop"}\n\n'
    )
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    resp = httpx.Response(200, headers={"content-type": "text/event-stream"}, content=anth_sse, request=req)
    os_obj = OpenUpstreamStream(
        response=resp, leg=leg, provider=prov, cred={"id": "c1"}, gate=GateResult(True),
        resolved_bridge=rb, effective_tx=tx, issuer_id="l1:c1", attempts=(), known_secrets=(),
    )
    res = asyncio.run(
        consume_upstream_stream(
            os_obj, src_proto="openai", session_id="s-b6", sidecar=None,
            client_caps=resolve_client_capabilities("openai"), bridge_to_json=False,
        )
    )
    assert res.ok is True and res.wire_trace is not None
    assert res.wire_trace["upstream_stream"] is not None
    assert res.wire_trace["client_stream"] is not None
    assert res.wire_trace["upstream_stream"]["terminal_seen"] is True
    assert res.wire_trace["client_stream"]["terminal_seen"] is True


def test_bug07_primed_stream_iter_aclose_restores_log_context() -> None:
    from app.atoms.L0_foundation.log_correlation import (
        LogCorrelationContext,
        RequestEventCollector,
        bind_log_context,
        get_active_secrets,
        get_event_collector,
        get_log_context,
        record_context_event,
    )

    observed: dict[str, object] = {}

    class _InnerGen:
        async def __anext__(self) -> bytes:
            raise StopAsyncIteration

        async def aclose(self) -> None:
            observed["ctx"] = get_log_context()
            observed["collector"] = get_event_collector()
            observed["secrets"] = get_active_secrets()
            record_context_event({"severity": "INFO", "category": "wire_trace", "event_code": "NH_WIRE_TRACE"})

    ctx = LogCorrelationContext(request_id="req-b7-aclose", trace_id="trc-b7")
    col = RequestEventCollector()
    with bind_log_context(ctx, collector=col, active_secrets=("custom-primed-sec-77",)):
        it = _PrimedStreamIter(b"data: first\n\n", _InnerGen())

    assert get_log_context() is None and get_event_collector() is None
    asyncio.run(it.aclose())
    assert observed["ctx"] == ctx
    assert observed["collector"] is col
    assert observed["secrets"] == ("custom-primed-sec-77",)
    assert len(col.snapshot()) == 1 and col.snapshot()[0]["request_id"] == "req-b7-aclose"


def test_rem08_rem10_consume_stream_sets_error_class_terminal_error_and_merges_live_traces() -> None:
    from protocol_bridge import DiagnosticWarning

    from app.atoms.L3_protocol_bridge.stream_sse_consumer import merge_live_attempt_traces
    from app.atoms.L3_protocol_bridge.upstream_exec_types import AttemptTrace

    prov = {"id": "p1", "protocol": "openai"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    rb = resolve_leg_capabilities(prov, leg)
    tx = translate_request(
        {"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        "openai",
        "openai",
        target_model="gpt-5",
        issuer_id="l1:c1",
        session_id="s-rem08",
    )
    sec = "sk-rem08-sse-secret-99"
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")

    err_sse = f'event: error\ndata: {{"error":{{"type":"server_error","message":"boom {sec}"}}}}\n\n'.encode("utf-8")
    os_err = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, content=err_sse, request=req),
        leg=leg, provider=prov, cred={"id": "c1"}, gate=GateResult(True),
        resolved_bridge=rb, effective_tx=tx, issuer_id="l1:c1", attempts=(), known_secrets=(sec,),
    )
    res_err = asyncio.run(
        consume_upstream_stream(
            os_err, src_proto="openai", session_id="s-rem08", sidecar=None,
            client_caps=resolve_client_capabilities("openai"), bridge_to_json=False,
        )
    )
    assert res_err.ok is False and res_err.status_code == 502
    assert res_err.error_class == "stream_error"
    assert res_err.terminal_error is not None
    assert sec not in str(res_err.terminal_error)
    assert res_err.wire_trace is not None

    class _TimeoutStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            raise httpx.ReadTimeout("stream timed out")
            yield b""  # pragma: no cover

    os_to = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_TimeoutStream(), request=req),
        leg=leg, provider=prov, cred={"id": "c1"}, gate=GateResult(True),
        resolved_bridge=rb, effective_tx=tx, issuer_id="l1:c1", attempts=(), known_secrets=(),
    )
    res_to = asyncio.run(
        consume_upstream_stream(
            os_to, src_proto="openai", session_id="s-rem08", sidecar=None,
            client_caps=resolve_client_capabilities("openai"), bridge_to_json=False,
        )
    )
    assert res_to.ok is False and res_to.status_code == 504 and res_to.error_class == "timeout"

    # merge_live_attempt_traces: merges tr_warnings on stream_ok=True without leaking prior attempt warnings
    prior_w = DiagnosticWarning(code="prior_only_warn", message="prior", field="f0")
    tr_w = DiagnosticWarning(code="sse_unknown_delta_keys", message="delta", field="f1")
    a1 = AttemptTrace(attempt_no=1, leg_id="l0", provider_id="p0", model_id="gpt-5", status_code=502)
    a2 = AttemptTrace(attempt_no=2, leg_id="l1", provider_id="p1", model_id="gpt-5", status_code=200)
    os_merged = OpenUpstreamStream(
        response=httpx.Response(200, content=b"", request=req),
        leg=leg, provider=prov, cred={"id": "c1"}, gate=GateResult(True),
        resolved_bridge=rb, effective_tx=tx, issuer_id="l1:c1",
        attempts=(a1, a2), known_secrets=(sec,), has_prior_error=True, warnings=(prior_w,),
    )
    merged_ok = merge_live_attempt_traces(
        os_merged, (tr_w,), stream_ok=True, final_st=200, err_cls="", err_msg="", ms=12.0,
    )
    assert len(merged_ok) == 2
    assert merged_ok[-1].latency_ms == 12.0
    codes_a2 = [w["code"] for w in merged_ok[-1].warnings]
    assert codes_a2 == ["sse_unknown_delta_keys"]

    merged_fail = merge_live_attempt_traces(
        os_merged, (tr_w,), stream_ok=False, final_st=504, err_cls="timeout", err_msg=f"timed out {sec}", ms=44.5,
    )
    assert merged_fail[-1].status_code == 504
    assert merged_fail[-1].error_class == "timeout"
    assert merged_fail[-1].latency_ms == 44.5
    assert sec not in merged_fail[-1].error_message
    assert [w["code"] for w in merged_fail[-1].warnings] == ["sse_unknown_delta_keys"]


def test_rem09_merge_live_attempt_traces_updates_latency_on_stream_ok() -> None:
    from app.atoms.L3_protocol_bridge.stream_sse_consumer import merge_live_attempt_traces
    from app.atoms.L3_protocol_bridge.upstream_exec_types import AttemptTrace

    prov = {"id": "p1", "protocol": "openai"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    rb = resolve_leg_capabilities(prov, leg)
    tx = translate_request(
        {"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        "openai", "openai", target_model="gpt-5", issuer_id="l1:c1", session_id="s-rem09",
    )
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    att = AttemptTrace(attempt_no=1, leg_id="l1", provider_id="p1", model_id="gpt-5", status_code=200, latency_ms=5.0)
    os_obj = OpenUpstreamStream(
        response=httpx.Response(200, content=b"", request=req),
        leg=leg, provider=prov, cred={"id": "c1"}, gate=GateResult(True),
        resolved_bridge=rb, effective_tx=tx, issuer_id="l1:c1", attempts=(att,), known_secrets=(),
    )
    updated = merge_live_attempt_traces(os_obj, (), stream_ok=True, final_st=200, err_cls="", err_msg="", ms=45.0)
    assert updated[-1].latency_ms == 45.0

    preserved = merge_live_attempt_traces(
        OpenUpstreamStream(
            response=httpx.Response(200, content=b"", request=req),
            leg=leg, provider=prov, cred={"id": "c1"}, gate=GateResult(True),
            resolved_bridge=rb, effective_tx=tx, issuer_id="l1:c1",
            attempts=(AttemptTrace(attempt_no=1, leg_id="l1", provider_id="p1", model_id="gpt-5", status_code=200, latency_ms=15.0),),
            known_secrets=(),
        ),
        (), stream_ok=True, final_st=200, err_cls="", err_msg="", ms=0.0,
    )
    assert preserved[-1].latency_ms == 15.0


def test_primed_stream_iter_aclose_idempotent_and_guards_running_asyncgen() -> None:
    import pytest

    # Subcase A: real async generator already running inside its finally during concurrent aclose()
    async def _run_concurrent_close() -> None:
        entered_finally = asyncio.Event()
        release_finally = asyncio.Event()

        async def _inner():
            try:
                yield b"chunk1"
                await asyncio.sleep(30)
            finally:
                entered_finally.set()
                await release_finally.wait()

        gen = _inner()
        first = await gen.__anext__()
        it = _PrimedStreamIter(first, gen)

        t1 = asyncio.create_task(gen.aclose())
        await entered_finally.wait()
        assert gen.ag_running is True
        await it.aclose()
        await it.aclose()
        release_finally.set()
        await t1

    asyncio.run(_run_concurrent_close())

    # Subcase B: RuntimeError("aclose(): asynchronous generator is already running") is suppressed & double-close is idempotent
    calls = {"n": 0}

    class _AlreadyRunningInner:
        async def __anext__(self) -> bytes:
            raise StopAsyncIteration

        async def aclose(self) -> None:
            calls["n"] += 1
            raise RuntimeError("aclose(): asynchronous generator is already running")

    async def _run_runtime_err() -> None:
        it = _PrimedStreamIter(b"first", _AlreadyRunningInner())
        await it.aclose()
        await it.aclose()

    asyncio.run(_run_runtime_err())
    assert calls["n"] == 1

    # Subcase C: unrelated RuntimeError is NOT swallowed
    class _OtherRuntimeErrInner:
        async def __anext__(self) -> bytes:
            raise StopAsyncIteration

        async def aclose(self) -> None:
            raise RuntimeError("unexpected close failure")

    with pytest.raises(RuntimeError, match="unexpected close failure"):
        asyncio.run(_PrimedStreamIter(b"first", _OtherRuntimeErrInner()).aclose())
