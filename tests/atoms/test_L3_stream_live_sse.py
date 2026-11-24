"""Unit tests for L3_protocol_bridge/stream_live_sse."""
from __future__ import annotations

import asyncio

import httpx
import pytest
from protocol_bridge import translate_request

from app.atoms.L2_domain.capability_and_gate import GateResult
from app.atoms.L3_protocol_bridge.bridge_capability_resolver import (
    resolve_client_capabilities,
    resolve_leg_capabilities,
)
from app.atoms.L3_protocol_bridge.inbound_adapter import adapt_inbound_request
from app.atoms.L3_protocol_bridge.stream_live_sse import iter_live_sse_stream
from app.atoms.L3_protocol_bridge.stream_log_flusher import StreamPreByteFailure
from app.atoms.L3_protocol_bridge.upstream_exec_types import OpenUpstreamStream


def test_iter_live_sse_stream_success_emits_bytes_and_logs() -> None:
    prov = {"id": "p1", "protocol": "openai"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    rb = resolve_leg_capabilities(prov, leg)
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        client_id="cli-1",
        request_id="req-live-1",
    )
    tx = translate_request(
        inbound.original_payload,
        "openai",
        "openai",
        target_model="gpt-5",
        issuer_id="l1:c1",
        session_id=inbound.session_id,
    )
    sse = (
        b'data: {"id":"1","object":"chat.completion.chunk","model":"gpt-5","choices":[{"index":0,"delta":{"role":"assistant","content":"ok"},"finish_reason":"stop"}]}\n\n'
        b"data: [DONE]\n\n"
    )
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    resp = httpx.Response(200, content=sse, request=req)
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
    logged: list[dict[str, object]] = []

    async def _run() -> bytes:
        gen = iter_live_sse_stream(
            os_obj,
            inbound=inbound,
            selection=None,
            client_caps=resolve_client_capabilities("openai"),
            sidecar=None,
            on_request_logged=lambda ev: logged.append(ev),
        )
        return b"".join([chunk async for chunk in gen])

    out = asyncio.run(_run())
    assert b"ok" in out
    assert len(logged) == 1


def test_iter_live_sse_stream_prebyte_exception_propagates_warnings() -> None:
    prov = {"id": "p1", "protocol": "openai"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    rb = resolve_leg_capabilities(prov, leg)
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        client_id="cli-1",
        request_id="req-live-2",
    )
    tx = translate_request(
        inbound.original_payload,
        "openai",
        "openai",
        target_model="gpt-5",
        issuer_id="l1:c1",
        session_id=inbound.session_id,
    )

    class _FailingStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            raise httpx.ReadTimeout("timed out")
            yield b""  # pragma: no cover

    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    resp = httpx.Response(200, stream=_FailingStream(), request=req)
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

    async def _run() -> None:
        gen = iter_live_sse_stream(
            os_obj,
            inbound=inbound,
            selection=None,
            client_caps=resolve_client_capabilities("openai"),
            sidecar=None,
        )
        await gen.__anext__()

    with pytest.raises(StreamPreByteFailure) as exc_info:
        asyncio.run(_run())
    assert exc_info.value.status_code == 504
    assert isinstance(exc_info.value.warnings, tuple)


def test_m7_r2_bug8_midstream_sse_terminal_error_frames_redacted() -> None:
    prov = {"id": "p1", "protocol": "openai"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    rb = resolve_leg_capabilities(prov, leg)
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        client_id="cli-1",
        request_id="req-live-r2",
    )
    tx = translate_request(
        inbound.original_payload, "openai", "openai", target_model="gpt-5", issuer_id="l1:c1", session_id=inbound.session_id,
    )
    sec = "opaque-midstream-secret-88"
    chunk1 = b'data: {"id":"1","object":"chat.completion.chunk","model":"gpt-5","choices":[{"index":0,"delta":{"role":"assistant","content":"hi "},"finish_reason":null}]}\n\n'
    chunk2 = f'data: {{"error":{{"message":"failed with {sec}","type":"server_error"}}}}\n\n'.encode("utf-8")

    class _TwoChunkStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield chunk1
            yield chunk2

    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    os_obj = OpenUpstreamStream(
        response=httpx.Response(200, stream=_TwoChunkStream(), request=req),
        leg=leg, provider=prov, cred={"id": "c1"}, gate=GateResult(True), resolved_bridge=rb,
        effective_tx=tx, issuer_id="l1:c1", attempts=(), known_secrets=(sec,),
    )

    async def _run() -> bytes:
        gen = iter_live_sse_stream(
            os_obj, inbound=inbound, selection=None, client_caps=resolve_client_capabilities("openai"), sidecar=None,
        )
        return b"".join([ch async for ch in gen])

    out = asyncio.run(_run()).decode("utf-8")
    assert "hi " in out
    assert sec not in out
    assert "[REDACTED]" in out

    pre_obj = OpenUpstreamStream(
        response=httpx.Response(200, content=chunk2, request=req),
        leg=leg, provider=prov, cred={"id": "c1"}, gate=GateResult(True), resolved_bridge=rb,
        effective_tx=tx, issuer_id="l1:c1", attempts=(), known_secrets=(sec,),
    )
    with pytest.raises(StreamPreByteFailure) as exc_info:
        asyncio.run(iter_live_sse_stream(
            pre_obj, inbound=inbound, selection=None, client_caps=resolve_client_capabilities("openai"), sidecar=None,
        ).__anext__())
    assert sec not in str(exc_info.value)
    assert sec not in str(exc_info.value.terminal_error)


def test_coalesced_first_chunk_content_before_error_yields_frames_and_redacts(tmp_path) -> None:
    from app.atoms.L1_persistence.repo_logs_metrics import get_request_detail
    from app.atoms.L1_persistence.schema_ddl import init_database
    import sqlite3

    db_path = tmp_path / "coalesced.db"
    init_database(db_path)
    prov = {"id": "p1", "protocol": "openai_responses"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    rb = resolve_leg_capabilities(prov, leg)
    payload = {
        "model": "gpt-5",
        "store": False,
        "stream": True,
        "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "hi"}]}],
    }
    inbound = adapt_inbound_request(
        endpoint_path="/v1/responses", headers={}, payload=payload, client_id="cli-1", request_id="req-coalesced-1",
    )
    tx = translate_request(
        inbound.original_payload,
        "openai_responses",
        "openai_responses",
        target_model="gpt-5",
        issuer_id="l1:c1",
        session_id=inbound.session_id,
    )
    sec = "sk-coalesced-secret-999"
    coalesced = (
        b'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"r_c","model":"gpt-5","status":"in_progress"}}\n\n'
        b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","sequence_number":1,"output_index":0,"delta":"Partial before fail"}\n\n'
        + f'event: error\ndata: {{"type":"error","error":{{"type":"server_error","message":"boom {sec}"}}}}\n\n'.encode("utf-8")
    )
    req = httpx.Request("POST", "https://api.openai.com/v1/responses")
    os_obj = OpenUpstreamStream(
        response=httpx.Response(200, content=coalesced, request=req),
        leg=leg,
        provider=prov,
        cred={"id": "c1"},
        gate=GateResult(True),
        resolved_bridge=rb,
        effective_tx=tx,
        issuer_id="l1:c1",
        attempts=(),
        known_secrets=(sec,),
    )

    async def _run() -> bytes:
        gen = iter_live_sse_stream(
            os_obj,
            inbound=inbound,
            selection=None,
            client_caps=resolve_client_capabilities("openai_responses"),
            sidecar=None,
            db_path=db_path,
        )
        return b"".join([ch async for ch in gen])

    out = asyncio.run(_run())
    out_text = out.decode("utf-8")
    assert len(out) > 0
    assert "Partial before fail" in out_text
    assert sec not in out_text
    assert "[REDACTED]" in out_text
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det = get_request_detail(rconn, "req-coalesced-1")
    assert det is not None
    assert det["outcome_category"] == "final_error"
    assert det["final_error_class"] == "stream_error"
    assert det["total_tokens"] == 0 and det["cost_vnd"] == 0.0


def test_iter_live_sse_stream_non_sse_content_type_and_tap_mode_drift_logging(
    caplog: pytest.LogCaptureFixture,
) -> None:
    import json
    from protocol_bridge import DiagnosticWarning, InMemoryLRUSidecar

    sec = "opaque-live-sse-secret-555"
    prompt_canary = "LIVE-SSE-CANARY-PROMPT"
    prov_g = {"id": "p-g", "protocol": "gemini_v1beta"}
    leg_g = {"id": "l-g", "provider_id": "p-g", "model_id": "gemini-3-pro"}
    rb_g = resolve_leg_capabilities(prov_g, leg_g)
    payload_g = {"contents": [{"role": "user", "parts": [{"text": prompt_canary}]}]}
    inbound_g = adapt_inbound_request(
        endpoint_path="/v1beta/models/gemini-3-pro:streamGenerateContent",
        headers={},
        payload=payload_g,
        client_id="cli-1",
        request_id="req-live-non-sse",
    )
    tx_g = translate_request(
        inbound_g.original_payload,
        "gemini_v1beta",
        "gemini_v1beta",
        target_model="gemini-3-pro",
        issuer_id="l-g:c1",
        session_id=inbound_g.session_id,
        stream=True,
    )
    req_g = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-3-pro:streamGenerateContent?alt=sse")
    arr_body = json.dumps([{"error": {"code": 400, "message": f"bad {sec}", "status": "INVALID_ARGUMENT"}}]).encode("utf-8")
    rel_a = {"n": 0}
    os_bad = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "application/json"}, content=arr_body, request=req_g),
        leg=leg_g,
        provider=prov_g,
        cred={"id": "c1"},
        gate=GateResult(True),
        resolved_bridge=rb_g,
        effective_tx=tx_g,
        issuer_id="l-g:c1",
        attempts=(),
        known_secrets=(sec,),
        _release_fn=lambda: rel_a.__setitem__("n", rel_a["n"] + 1),
    )
    with pytest.raises(StreamPreByteFailure) as exc_info:
        asyncio.run(
            iter_live_sse_stream(
                os_bad, inbound=inbound_g, selection=None, client_caps=resolve_client_capabilities("gemini_v1beta"), sidecar=None
            ).__anext__()
        )
    assert exc_info.value.status_code == 502
    assert rel_a["n"] == 1
    assert exc_info.value.warnings and exc_info.value.warnings[0].code == "sse_non_sse_content_type"
    assert exc_info.value.error_wire_shape["body_kind"] == "json_array"
    assert sec not in str(exc_info.value) and sec not in json.dumps(exc_info.value.error_wire_shape)

    # Tap mode drift diagnostics + open_stream.warnings + sidecar.drain_warnings
    sidecar = InMemoryLRUSidecar(max_entries=1, max_total_bytes=4096)
    sidecar.set_bytes("pb:sc:old", b'{"x":1}')
    sidecar.set_bytes("pb:sc:new", b'{"y":2}')
    drifted_sse = (
        f'data: {{"candidates":[{{"index":0,"finishReason":"STOP","content":{{"role":"model","parts":[{{"text":"{prompt_canary}","thought_signature":"sig_tap_{sec}"}}]}}}}],"usageMetadata":{{"promptTokenCount":5,"candidatesTokenCount":2,"totalTokenCount":7}}}}\n\n'.encode("utf-8")
    )
    os_tap = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, content=drifted_sse, request=req_g),
        leg=leg_g,
        provider=prov_g,
        cred={"id": "c1"},
        gate=GateResult(True),
        resolved_bridge=rb_g,
        effective_tx=tx_g,
        issuer_id="l-g:c1",
        attempts=(),
        known_secrets=(sec,),
        warnings=(DiagnosticWarning(code="req_custom_warn", message="req warn", field="thinking", spec_ref="S01"),),
    )

    async def _run_tap() -> bytes:
        gen = iter_live_sse_stream(
            os_tap,
            inbound=inbound_g,
            selection=None,
            client_caps=resolve_client_capabilities("gemini_v1beta"),
            sidecar=sidecar,
        )
        return b"".join([ch async for ch in gen])

    with caplog.at_level("WARNING", logger="app.atoms.L3_protocol_bridge.stream_live_sse.atom"):
        out_tap = asyncio.run(_run_tap())
    assert prompt_canary.encode("utf-8") in out_tap
    drifts = [getattr(r, "pb_drift") for r in caplog.records if hasattr(r, "pb_drift")]
    codes = {d["code"] for d in drifts}
    assert {"req_custom_warn", "sse_unknown_delta_keys"} <= codes
    assert "sidecar_lru_evicted" not in codes
    assert "sidecar_lru_evicted" in {w.code for w in sidecar.drain_warnings()}
    delta_rec = next(d for d in drifts if d["code"] == "sse_unknown_delta_keys")
    assert delta_rec.get("wire_shape") is not None
    dumped = json.dumps(drifts)
    assert sec not in dumped and prompt_canary not in dumped
