"""Unit tests for L3_protocol_bridge/stream_live_sse."""
from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest
from protocol_bridge import translate_request

from app.atoms.L2_domain.capability_and_gate import GateResult
from app.atoms.L2_domain.error_script_custom_rules import clear_all_failure_streaks
from app.atoms.L2_domain.stream_health_guard import clear_stream_health_state
from app.atoms.L3_protocol_bridge.bridge_capability_resolver import (
    resolve_client_capabilities,
    resolve_leg_capabilities,
)
from app.atoms.L3_protocol_bridge.inbound_adapter import adapt_inbound_request
from app.atoms.L3_protocol_bridge.stream_live_sse import iter_live_sse_stream
from app.atoms.L3_protocol_bridge.stream_log_flusher import StreamPreByteFailure
from app.atoms.L3_protocol_bridge.upstream_exec_types import OpenUpstreamStream


@pytest.fixture(autouse=True)
def _reset_live_sse_ram_state():
    clear_stream_health_state()
    clear_all_failure_streaks()
    yield
    clear_stream_health_state()
    clear_all_failure_streaks()


def test_iter_live_sse_stream_success_emits_bytes_and_logs(tmp_path) -> None:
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
    # 0.7.1 contract: the live bundle is published only after a successful DB commit, so the
    # stream needs a real (temporary) database for the post-commit fan-out to happen at all.
    from app.atoms.L1_persistence.schema_ddl import init_database

    db_path = tmp_path / "live_success.db"
    init_database(db_path)

    async def _run() -> bytes:
        gen = iter_live_sse_stream(
            os_obj,
            inbound=inbound,
            selection=None,
            client_caps=resolve_client_capabilities("openai"),
            sidecar=None,
            db_path=db_path,
            on_request_logged=lambda ev: logged.append(ev),
        )
        return b"".join([chunk async for chunk in gen])

    out = asyncio.run(_run())
    assert b"ok" in out
    assert len(logged) == 1
    ev = logged[0]
    assert ev["event"] == "request_logged"
    data = ev["data"]
    assert data["request_id"] == "req-live-1"
    assert data["schema_version"] == 1
    assert isinstance(data["published_at"], str) and data["published_at"]
    assert data["request"]["revision"] >= 1
    assert data["prompt"]["revision"] == data["request"]["revision"]
    assert data["session"]["revision"] == data["request"]["revision"]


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


def test_bug06_live_sse_enables_verify_outbound_wire_trace_and_self_heal(tmp_path) -> None:
    import json
    import sqlite3
    from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, RequestEventCollector, bind_log_context
    from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle
    from app.atoms.L1_persistence.schema_ddl import init_database

    db_path = tmp_path / "b6_live.db"
    init_database(db_path)
    prov = {"id": "p-ant", "protocol": "anthropic"}
    leg = {"id": "l-ant", "provider_id": "p-ant", "model_id": "claude-sonnet-4"}
    rb = resolve_leg_capabilities(prov, leg)
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "claude-sonnet-4", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        client_id="cli-1",
        request_id="req-live-b6",
    )
    tx = translate_request(
        inbound.original_payload, "openai", "anthropic",
        target_model="claude-sonnet-4", issuer_id="l-ant:c1", session_id=inbound.session_id,
    )
    anth_sse = (
        b'event: message_start\ndata: {"type":"message_start","message":{"id":"m1","type":"message","role":"assistant","model":"claude-sonnet-4","content":[],"usage":{"input_tokens":4,"output_tokens":0}}}\n\n'
        b'event: content_block_start\ndata: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}\n\n'
        b'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"hi"}}\n\n'
        b'event: content_block_stop\ndata: {"type":"content_block_stop","index":0}\n\n'
        b'event: message_delta\ndata: {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":2}}\n\n'
        b'event: message_stop\ndata: {"type":"message_stop"}\n\n'
    )
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    os_obj = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, content=anth_sse, request=req),
        leg=leg, provider=prov, cred={"id": "c1"}, gate=GateResult(True), resolved_bridge=rb,
        effective_tx=tx, issuer_id="l-ant:c1", attempts=(), known_secrets=(),
    )

    async def _run() -> bytes:
        with bind_log_context(LogCorrelationContext(request_id="req-live-b6", trace_id="trc-b6"), collector=RequestEventCollector()):
            gen = iter_live_sse_stream(
                os_obj, inbound=inbound, selection=None, client_caps=resolve_client_capabilities("openai"),
                sidecar=None, db_path=db_path,
            )
            return b"".join([ch async for ch in gen])

    out = asyncio.run(_run())
    assert b"hi" in out
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        bundle = get_request_diagnostics_bundle(rconn, "req-live-b6")
    wt = next(e for e in bundle["diagnostics"] if e["event_code"] in ("NH_WIRE_TRACE", "NH_WIRE_ANOMALY"))
    ws = wt["wire_shape"] if isinstance(wt["wire_shape"], dict) else json.loads(wt["wire_shape"])
    assert ws["stages"]["upstream_res"].get("skipped") is not True
    assert ws["stages"]["client_res"].get("skipped") is not True
    assert ws["stages"]["upstream_res"]["terminal_seen"] is True
    assert ws["stages"]["client_res"]["terminal_seen"] is True


def test_bug10_split_err_terminator_and_eof_truncation_pending_separator(tmp_path) -> None:
    import json
    import sqlite3
    from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, RequestEventCollector, bind_log_context
    from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle
    from app.atoms.L1_persistence.schema_ddl import init_database

    db_path = tmp_path / "b10_live.db"
    init_database(db_path)

    # (a) Chunk 1 ends with single '\n' on terminal error, Chunk 2 provides terminating '\n'
    prov_r = {"id": "p-r", "protocol": "openai_responses"}
    leg_r = {"id": "l-r", "provider_id": "p-r", "model_id": "gpt-5"}
    rb_r = resolve_leg_capabilities(prov_r, leg_r)
    pay_r = {"model": "gpt-5", "store": False, "stream": True, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "hi"}]}]}
    inb_r = adapt_inbound_request(endpoint_path="/v1/responses", headers={}, payload=pay_r, client_id="cli-1", request_id="req-b10-a")
    tx_r = translate_request(inb_r.original_payload, "openai_responses", "openai_responses", target_model="gpt-5", issuer_id="l-r:c1", session_id=inb_r.session_id)

    class _SplitErrStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield (
                b'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"r1","model":"gpt-5","status":"in_progress"}}\n\n'
                b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","sequence_number":1,"output_index":0,"delta":"ok"}\n\n'
            )
            yield b'event: error\ndata: {"type":"error","error":{"type":"server_error","message":"split boom"}}\n'
            yield b"\n"

    req_r = httpx.Request("POST", "https://api.openai.com/v1/responses")
    os_a = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_SplitErrStream(), request=req_r),
        leg=leg_r, provider=prov_r, cred={"id": "c1"}, gate=GateResult(True), resolved_bridge=rb_r,
        effective_tx=tx_r, issuer_id="l-r:c1", attempts=(), known_secrets=(),
    )

    async def _run_a() -> bytes:
        with bind_log_context(LogCorrelationContext(request_id="req-b10-a", trace_id="trc-b10-a"), collector=RequestEventCollector()):
            gen = iter_live_sse_stream(
                os_a, inbound=inb_r, selection=None, client_caps=resolve_client_capabilities("openai_responses"),
                sidecar=None, db_path=db_path,
            )
            return b"".join([ch async for ch in gen])

    out_a = asyncio.run(_run_a())
    assert out_a.endswith(b'\n\n') and out_a.count(b'event: error\n') == 1
    error_a = json.loads(out_a.decode().split('event: error\ndata: ', 1)[1])
    assert error_a['code'] == 'server_error' and error_a['message'] == '502 upstream stream failed: split boom'
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        b_a = get_request_diagnostics_bundle(rconn, "req-b10-a")
    wt_a = next(e for e in b_a["diagnostics"] if e["event_code"] in ("NH_WIRE_TRACE", "NH_WIRE_ANOMALY"))
    ws_a = wt_a["wire_shape"] if isinstance(wt_a["wire_shape"], dict) else json.loads(wt_a["wire_shape"])
    assert ws_a["stages"]["upstream_res"]["terminal_seen"] is True

    # (b) EOF truncation with unterminated pending lines must emit '\n' separator before format_sse_error_event
    prov_a = {"id": "p-a", "protocol": "anthropic"}
    leg_a = {"id": "l-a", "provider_id": "p-a", "model_id": "claude-sonnet-4"}
    rb_a = resolve_leg_capabilities(prov_a, leg_a)
    pay_a = {"model": "claude-sonnet-4", "max_tokens": 64, "stream": True, "messages": [{"role": "user", "content": "hi"}]}
    inb_a = adapt_inbound_request(endpoint_path="/v1/messages", headers={}, payload=pay_a, client_id="cli-1", request_id="req-b10-b")
    tx_a = translate_request(inb_a.original_payload, "anthropic", "anthropic", target_model="claude-sonnet-4", issuer_id="l-a:c1", session_id=inb_a.session_id)

    class _TruncPendingStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield (
                b'event: message_start\ndata: {"type":"message_start","message":{"id":"m1","type":"message","role":"assistant","model":"claude-sonnet-4","content":[],"usage":{"input_tokens":1,"output_tokens":0}}}\n\n'
                b'event: content_block_start\ndata: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}\n\n'
            )
            yield b'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"half"}}\n'

    req_a = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    os_b = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_TruncPendingStream(), request=req_a),
        leg=leg_a, provider=prov_a, cred={"id": "c1"}, gate=GateResult(True), resolved_bridge=rb_a,
        effective_tx=tx_a, issuer_id="l-a:c1", attempts=(), known_secrets=(),
    )

    async def _run_b() -> bytes:
        gen = iter_live_sse_stream(
            os_b, inbound=inb_a, selection=None, client_caps=resolve_client_capabilities("anthropic"), sidecar=None,
        )
        return b"".join([ch async for ch in gen])

    out_b = asyncio.run(_run_b()).decode("utf-8")
    frames = [f for f in out_b.split("\n\n") if f.strip()]
    last_frame = frames[-1]
    data_lines = [ln[5:].lstrip() for ln in last_frame.splitlines() if ln.startswith("data:")]
    assert len(data_lines) == 1
    parsed_err = json.loads(data_lines[0])
    assert parsed_err["type"] == "error" and "truncated" in parsed_err["error"]["message"].lower()


def test_rem10_midstream_timeout_logs_504_and_stream_ok_merges_tr_warnings(tmp_path) -> None:
    import sqlite3
    from app.atoms.L1_persistence.repo_logs_metrics import get_request_detail
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L3_protocol_bridge.upstream_exec_types import AttemptTrace

    db_path = tmp_path / "rem10.db"
    init_database(db_path)

    # Subcase A: mid-stream timeout after >= 1 frame -> logs 504 on request_logs and request_attempts
    prov = {"id": "p1", "protocol": "openai"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    rb = resolve_leg_capabilities(prov, leg)
    inb_a = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={},
        payload={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        client_id="cli-1", request_id="req-rem10-to",
    )
    tx_a = translate_request(
        inb_a.original_payload, "openai", "openai", target_model="gpt-5", issuer_id="l1:c1", session_id=inb_a.session_id,
    )

    class _MidTimeoutStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"id":"1","object":"chat.completion.chunk","model":"gpt-5","choices":[{"index":0,"delta":{"role":"assistant","content":"hi "},"finish_reason":null}]}\n\n'
            raise httpx.ReadTimeout("midstream read timeout")

    req_a = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    att_a = AttemptTrace(attempt_no=1, leg_id="l1", provider_id="p1", model_id="gpt-5", status_code=200, stream=True)
    os_a = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_MidTimeoutStream(), request=req_a),
        leg=leg, provider=prov, cred={"id": "c1"}, gate=GateResult(True), resolved_bridge=rb,
        effective_tx=tx_a, issuer_id="l1:c1", attempts=(att_a,), known_secrets=(),
    )

    async def _run_a() -> bytes:
        gen = iter_live_sse_stream(
            os_a, inbound=inb_a, selection=None, client_caps=resolve_client_capabilities("openai"),
            sidecar=None, db_path=db_path,
        )
        return b"".join([ch async for ch in gen])

    out_a = asyncio.run(_run_a())
    assert b"hi " in out_a
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det_a = get_request_detail(rconn, "req-rem10-to")
    assert det_a is not None
    assert det_a["status_code"] == 504
    assert det_a["final_error_class"] == "timeout"
    assert det_a["attempts"][0]["status_code"] == 504
    assert det_a["attempts"][0]["error_class"] == "timeout"

    # Subcase B: stream_ok=True with tr.warnings merges warnings into AttemptTrace (warnings_count >= 1)
    prov_g = {"id": "p-g", "protocol": "gemini_v1beta"}
    leg_g = {"id": "l-g", "provider_id": "p-g", "model_id": "gemini-3-pro"}
    rb_g = resolve_leg_capabilities(prov_g, leg_g)
    inb_b = adapt_inbound_request(
        endpoint_path="/v1beta/models/gemini-3-pro:streamGenerateContent", headers={},
        payload={"contents": [{"role": "user", "parts": [{"text": "hi"}]}]},
        client_id="cli-1", request_id="req-rem10-warn",
    )
    tx_b = translate_request(
        inb_b.original_payload, "gemini_v1beta", "gemini_v1beta",
        target_model="gemini-3-pro", issuer_id="l-g:c1", session_id=inb_b.session_id, stream=True,
    )
    drifted_sse = (
        b'data: {"candidates":[{"index":0,"finishReason":"STOP","content":{"role":"model","parts":[{"text":"ok","thought_signature":"sig_1"}]}}],"usageMetadata":{"promptTokenCount":5,"candidatesTokenCount":2,"totalTokenCount":7}}\n\n'
    )
    req_g = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-3-pro:streamGenerateContent?alt=sse")
    att_b = AttemptTrace(attempt_no=1, leg_id="l-g", provider_id="p-g", model_id="gemini-3-pro", status_code=200, stream=True)
    os_b = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, content=drifted_sse, request=req_g),
        leg=leg_g, provider=prov_g, cred={"id": "c1"}, gate=GateResult(True), resolved_bridge=rb_g,
        effective_tx=tx_b, issuer_id="l-g:c1", attempts=(att_b,), known_secrets=(),
    )

    async def _run_b() -> bytes:
        gen = iter_live_sse_stream(
            os_b, inbound=inb_b, selection=None, client_caps=resolve_client_capabilities("gemini_v1beta"),
            sidecar=None, db_path=db_path,
        )
        return b"".join([ch async for ch in gen])

    out_b = asyncio.run(_run_b())
    assert b"ok" in out_b
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det_b = get_request_detail(rconn, "req-rem10-warn")
    assert det_b is not None
    assert det_b["status_code"] == 200
    assert det_b["attempts"][0]["warnings_count"] >= 1


def test_rem08_pre_byte_term_error_redacts_nested_secrets_and_rem09_live_latency(tmp_path) -> None:
    import json
    import sqlite3
    import time
    from app.atoms.L1_persistence.repo_logs_metrics import get_request_detail
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L3_protocol_bridge.stream_live_sse.atom import _pre_byte_term_error
    from app.atoms.L3_protocol_bridge.upstream_exec_types import AttemptTrace

    sec = "sk-rem08-nested-live-secret-999"

    class _FakeNestedTr:
        terminal_error = {
            "type": "error",
            "message": f"top {sec}",
            "error": {"type": "api_error", "message": f"nested {sec}"},
            "nested_list": [f"item {sec}", {"deep": f"deep {sec}"}],
        }
        warnings = ()

        def wire_trace_summary(self):
            return {"upstream_stream": {"terminal_seen": True}}

    err_msg, exc = _pre_byte_term_error(_FakeNestedTr(), (sec,))
    assert sec not in err_msg
    assert exc.terminal_error is not None
    dumped = json.dumps(exc.terminal_error)
    assert sec not in dumped
    assert exc.terminal_error["error"]["message"] == "nested [REDACTED]"
    assert exc.terminal_error["nested_list"][0] == "item [REDACTED]"
    assert exc.terminal_error["nested_list"][1]["deep"] == "deep [REDACTED]"

    class _FakeNoneTr:
        terminal_error = None
        warnings = ()

        def wire_trace_summary(self):
            return None

    _, exc_none = _pre_byte_term_error(_FakeNoneTr(), (sec,))
    assert exc_none.terminal_error is None

    # REM-09: live SSE stream_ok=True updates request_attempts.latency_ms to include stream duration
    db_path = tmp_path / "rem09_live.db"
    init_database(db_path)
    prov = {"id": "p1", "protocol": "openai"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    rb = resolve_leg_capabilities(prov, leg)
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={},
        payload={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        client_id="cli-1", request_id="req-rem09-live",
    )
    tx = translate_request(
        inbound.original_payload, "openai", "openai", target_model="gpt-5", issuer_id="l1:c1", session_id=inbound.session_id,
    )

    class _SlowLiveStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"id":"1","object":"chat.completion.chunk","model":"gpt-5","choices":[{"index":0,"delta":{"role":"assistant","content":"hi"},"finish_reason":null}]}\n\n'
            await asyncio.sleep(0.03)
            yield b'data: {"id":"1","object":"chat.completion.chunk","model":"gpt-5","choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\n'
            yield b"data: [DONE]\n\n"

    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    att = AttemptTrace(attempt_no=1, leg_id="l1", provider_id="p1", model_id="gpt-5", status_code=200, stream=True, latency_ms=1.0)
    os_obj = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_SlowLiveStream(), request=req),
        leg=leg, provider=prov, cred={"id": "c1"}, gate=GateResult(True), resolved_bridge=rb,
        effective_tx=tx, issuer_id="l1:c1", attempts=(att,), known_secrets=(),
    )

    async def _run_live() -> bytes:
        t0 = time.perf_counter()
        gen = iter_live_sse_stream(
            os_obj, inbound=inbound, selection=None, client_caps=resolve_client_capabilities("openai"),
            sidecar=None, db_path=db_path, start_mono=t0,
        )
        return b"".join([ch async for ch in gen])

    out = asyncio.run(_run_live())
    assert b"hi" in out
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det = get_request_detail(rconn, "req-rem09-live")
    assert det is not None
    assert det["status_code"] == 200
    assert det["attempts"][0]["latency_ms"] >= 20.0


def test_live_sse_aclose_under_none_contextvars_preserves_trace_id_and_wire_trace(tmp_path) -> None:
    import json
    import sqlite3
    from app.atoms.L0_foundation.log_correlation import (
        LogCorrelationContext,
        RequestEventCollector,
        bind_log_context,
        get_event_collector,
        get_log_context,
    )
    from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle
    from app.atoms.L1_persistence.repo_logs_metrics import get_request_detail
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L3_protocol_bridge.upstream_exec_types import AttemptTrace

    db_path = tmp_path / "gc_none_ctx.db"
    init_database(db_path)
    prov = {"id": "p-x", "protocol": "openai_responses"}
    leg = {"id": "l-x", "provider_id": "p-x", "model_id": "gpt-5"}
    rb = resolve_leg_capabilities(prov, leg)
    pay = {"model": "gpt-5", "store": False, "stream": True, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "hi"}]}]}
    inb = adapt_inbound_request(endpoint_path="/v1/responses", headers={}, payload=pay, client_id="cli-1", request_id="req-live-gc-none")
    tx = translate_request(inb.original_payload, "openai_responses", "openai_responses", target_model="gpt-5", issuer_id="l-x:c1", session_id=inb.session_id)

    class _HangingAfterDeltaStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield (
                b'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"r1","model":"gpt-5","status":"in_progress"}}\n\n'
                b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","sequence_number":1,"output_index":0,"delta":"hi"}\n\n'
            )
            await asyncio.sleep(30)

    req = httpx.Request("POST", "https://api.openai.com/v1/responses")
    att = AttemptTrace(attempt_no=1, leg_id="l-x", provider_id="p-x", model_id="gpt-5", status_code=200, stream=True, attempt_uid="req-live-gc-none:a1")
    os_obj = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_HangingAfterDeltaStream(), request=req),
        leg=leg, provider=prov, cred={"id": "c1"}, gate=GateResult(True), resolved_bridge=rb,
        effective_tx=tx, issuer_id="l-x:c1", attempts=(att,), known_secrets=(),
    )

    async def _run() -> None:
        ctx = LogCorrelationContext(request_id="req-live-gc-none", trace_id="trc-live-gc-none", attempt_no=1, attempt_uid="req-live-gc-none:a1")
        with bind_log_context(ctx, collector=RequestEventCollector()):
            gen = iter_live_sse_stream(
                os_obj, inbound=inb, selection=None, client_caps=resolve_client_capabilities("openai_responses"),
                sidecar=None, db_path=db_path,
            )
            first = await gen.__anext__()
            assert b"hi" in first
        assert get_log_context() is None and get_event_collector() is None
        await gen.aclose()

    asyncio.run(_run())
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det = get_request_detail(rconn, "req-live-gc-none")
        bundle = get_request_diagnostics_bundle(rconn, "req-live-gc-none")
    assert det is not None
    assert det["status_code"] == 499
    assert det["final_error_class"] == "client_disconnected"
    assert det["trace_id"] == "trc-live-gc-none"
    wt = next(e for e in bundle["diagnostics"] if e["event_code"] == "NH_WIRE_TRACE")
    assert wt["request_id"] == "req-live-gc-none"
    assert wt["trace_id"] == "trc-live-gc-none"
    ws = wt["wire_shape"] if isinstance(wt["wire_shape"], dict) else json.loads(wt["wire_shape"])
    assert ws["error_stage"]["code"] == "client_disconnect"


def test_live_sse_aclose_under_foreign_contextvars_does_not_hijack_or_steal_collector(tmp_path) -> None:
    import sqlite3
    from app.atoms.L0_foundation.log_correlation import (
        LogCorrelationContext,
        RequestEventCollector,
        bind_log_context,
        get_event_collector,
        get_log_context,
        record_context_event,
    )
    from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle
    from app.atoms.L1_persistence.repo_logs_metrics import get_request_detail
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L3_protocol_bridge.upstream_exec_types import AttemptTrace

    db_path = tmp_path / "gc_foreign_ctx.db"
    init_database(db_path)
    prov = {"id": "p-x", "protocol": "openai_responses"}
    leg = {"id": "l-x", "provider_id": "p-x", "model_id": "gpt-5"}
    rb = resolve_leg_capabilities(prov, leg)
    pay = {"model": "gpt-5", "store": False, "stream": True, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "hi"}]}]}
    inb = adapt_inbound_request(endpoint_path="/v1/responses", headers={}, payload=pay, client_id="cli-1", request_id="req-live-gc-a")
    tx = translate_request(inb.original_payload, "openai_responses", "openai_responses", target_model="gpt-5", issuer_id="l-x:c1", session_id=inb.session_id)

    class _HangingAfterDeltaStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield (
                b'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"r2","model":"gpt-5","status":"in_progress"}}\n\n'
                b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","sequence_number":1,"output_index":0,"delta":"hi"}\n\n'
            )
            await asyncio.sleep(30)

    req = httpx.Request("POST", "https://api.openai.com/v1/responses")
    att = AttemptTrace(attempt_no=1, leg_id="l-x", provider_id="p-x", model_id="gpt-5", status_code=200, stream=True, attempt_uid="req-live-gc-a:a1")
    os_obj = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_HangingAfterDeltaStream(), request=req),
        leg=leg, provider=prov, cred={"id": "c1"}, gate=GateResult(True), resolved_bridge=rb,
        effective_tx=tx, issuer_id="l-x:c1", attempts=(att,), known_secrets=(),
    )

    foreign_col = RequestEventCollector()

    async def _run() -> None:
        ctx_a = LogCorrelationContext(request_id="req-live-gc-a", trace_id="trc-live-gc-a", attempt_no=1, attempt_uid="req-live-gc-a:a1")
        with bind_log_context(ctx_a, collector=RequestEventCollector()):
            gen = iter_live_sse_stream(
                os_obj, inbound=inb, selection=None, client_caps=resolve_client_capabilities("openai_responses"),
                sidecar=None, db_path=db_path,
            )
            assert b"hi" in await gen.__anext__()

        ctx_b = LogCorrelationContext(request_id="req-foreign-b", trace_id="trc-foreign-b", attempt_no=4, attempt_uid="req-foreign-b:a4")
        with bind_log_context(ctx_b, collector=foreign_col):
            record_context_event({"severity": "INFO", "category": "routing_gate", "event_code": "NH_GATE_BLOCKED_LEG", "message_redacted": "foreign"})
            await gen.aclose()
            assert get_log_context() == ctx_b
            assert get_event_collector() is foreign_col

    asyncio.run(_run())
    foreign_events = foreign_col.snapshot()
    assert len(foreign_events) == 1
    assert foreign_events[0]["event_code"] == "NH_GATE_BLOCKED_LEG"
    assert foreign_events[0]["request_id"] == "req-foreign-b"

    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det = get_request_detail(rconn, "req-live-gc-a")
        bundle = get_request_diagnostics_bundle(rconn, "req-live-gc-a")
    assert det is not None
    assert det["status_code"] == 499
    assert det["trace_id"] == "trc-live-gc-a"
    codes = [e["event_code"] for e in bundle["diagnostics"]]
    # 0.7.5: shield commit telemetry joins the bundle, but EOF flush runs under the foreign
    # context — the captured-context fallback must still attribute it to request A.
    assert codes == ["NH_STREAM_PRECOMMIT_COMMITTED", "NH_WIRE_TRACE"]
    assert bundle["diagnostics"][0]["request_id"] == "req-live-gc-a"
    assert bundle["diagnostics"][0]["trace_id"] == "trc-live-gc-a"
    assert bundle["diagnostics"][0]["context"]["commit_reason"] == "non_holdable"


def test_iter_live_sse_stream_failover_attempt_latency_isolated_from_prior_attempts(tmp_path: Path) -> None:
    import sqlite3
    import time
    import httpx
    from protocol_bridge import translate_request
    from app.atoms.L1_persistence.repo_logs_metrics import get_request_detail
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L3_protocol_bridge.upstream_exec_types import AttemptTrace

    db_path = tmp_path / "failover_att_latency.db"
    init_database(db_path)
    prov = {"id": "p-cli", "protocol": "openai_responses"}
    leg = {"id": "CLI-1", "provider_id": "p-cli", "model_id": "gpt-5"}
    rb = resolve_leg_capabilities(prov, leg)
    pay = {"model": "gpt-5", "store": False, "stream": True, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "hi"}]}]}
    inb = adapt_inbound_request(endpoint_path="/v1/responses", headers={}, payload=pay, client_id="cli-1", request_id="req-failover-ms")
    tx = translate_request(inb.original_payload, "openai_responses", "openai_responses", target_model="gpt-5", issuer_id="CLI-1:c2", session_id=inb.session_id)

    class _OkStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield (
                b'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"r1","model":"gpt-5","status":"in_progress"}}\n\n'
                b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","sequence_number":1,"output_index":0,"delta":"ok"}\n\n'
                b'event: response.completed\ndata: {"type":"response.completed","sequence_number":2,"response":{"id":"r1","status":"completed","usage":{"input_tokens":10,"output_tokens":2,"total_tokens":12}}}\n\n'
            )

    req = httpx.Request("POST", "https://api.example.com/v1/responses")
    att1 = AttemptTrace(attempt_no=1, leg_id="XING-5", provider_id="p-x", model_id="m-x", status_code=502, error_class="5xx", latency_ms=50000.0, attempt_uid="req-failover-ms:a1")
    att2 = AttemptTrace(attempt_no=2, leg_id="CLI-1", provider_id="p-cli", model_id="gpt-5", status_code=200, stream=True, latency_ms=120.0, attempt_uid="req-failover-ms:a2")
    os_obj = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_OkStream(), request=req),
        leg=leg, provider=prov, cred={"id": "c2"}, gate=GateResult(True), resolved_bridge=rb,
        effective_tx=tx, issuer_id="CLI-1:c2", attempts=(att1, att2), known_secrets=(), has_prior_error=True,
    )

    async def _run() -> list[bytes]:
        gen = iter_live_sse_stream(
            os_obj, inbound=inb, selection=None, client_caps=resolve_client_capabilities("openai_responses"),
            sidecar=None, db_path=db_path, start_mono=time.perf_counter() - 50.0,
        )
        return [chunk async for chunk in gen]

    chunks = asyncio.run(_run())
    assert b"ok" in b"".join(chunks)

    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det = get_request_detail(rconn, "req-failover-ms")
        atts = rconn.execute(
            "SELECT * FROM request_attempts WHERE request_log_id = ? ORDER BY attempt_no",
            (int(det["id"]),),
        ).fetchall()
    assert det is not None
    assert det["latency_ms"] >= 50000.0
    assert len(atts) == 2
    assert atts[0]["latency_ms"] == 50000.0
    assert 120.0 <= atts[1]["latency_ms"] < 5000.0


@pytest.mark.parametrize(('kind', 'cause', 'top_level'), [
    ('upstream_error', 'relay broke', False),
    ('upstream_stream_read_error', 'Upstream response stream was interrupted', True),
    ('upstream_stream_read_error', 'Connection closed by peer', True),
])
@pytest.mark.parametrize('tap', [False, True])
def test_failed_long_responses_emits_one_server_terminal_preserves_deltas_and_warnings(
    tap, caplog, tmp_path, kind, cause, top_level,
):
    import json
    import sqlite3
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle
    from app.atoms.L1_persistence.repo_logs_metrics import get_request_detail

    db_path = tmp_path / 'long-stream.db'
    init_database(db_path)
    from dataclasses import replace
    from protocol_bridge import InMemoryLRUSidecar

    prov = {'id': 'p-long', 'protocol': 'openai_responses'}
    leg = {'id': 'l-long', 'provider_id': 'p-long', 'model_id': 'gpt-5'}
    rb = resolve_leg_capabilities(prov, leg)
    payload = {'model': 'gpt-5', 'store': False, 'stream': True, 'input': 'hi'}
    inbound = adapt_inbound_request(
        endpoint_path='/v1/responses', headers={}, payload=payload, client_id='cli-long', request_id=f'req-long-{tap}',
    )
    tx = translate_request(
        inbound.original_payload, 'openai_responses', 'openai_responses', target_model='gpt-5',
        issuer_id='l-long:c-long', session_id=inbound.session_id,
    )
    if not tap:
        tx = replace(tx, tool_alias_map={'unused_alias': 'original_tool'})
    events = [
        {'type': 'response.created', 'sequence_number': 0, 'response': {'id': 'r-long', 'model': 'gpt-5', 'status': 'in_progress'}},
        {'type': 'response.output_item.added', 'sequence_number': 1, 'output_index': 0,
         'item': {'id': 'rs-long', 'type': 'reasoning', 'summary': []}},
        {'type': 'response.reasoning_summary_text.delta', 'sequence_number': 2, 'output_index': 0,
         'item_id': 'rs-long', 'summary_index': 0, 'delta': 'Reasoning retained'},
        {'type': 'response.output_item.added', 'sequence_number': 3, 'output_index': 1,
         'item': {'id': 'msg-long', 'type': 'message', 'role': 'assistant', 'content': []}},
    ]
    events += [
        {'type': 'response.output_text.delta', 'sequence_number': n + 4, 'output_index': 1,
         'content_index': 0, 'item_id': 'msg-long', 'delta': f'text-{n:03d}|'} for n in range(120)
    ]
    secret = 'opaque-long-stream-secret'
    terminal_cause = {'code': kind, 'message': f'{cause} {secret}'}
    events.append({'type': 'error', 'sequence_number': 0, **terminal_cause, 'param': None} if top_level else {
        'type': 'response.failed', 'sequence_number': 0,
        'response': {'id': 'r-long', 'status': 'failed', 'error': terminal_cause},
    })
    frames = [f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode() for event in events]

    class LongStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            for frame in frames:
                yield frame

    sidecar = InMemoryLRUSidecar()
    req = httpx.Request('POST', 'https://offline.invalid/v1/responses')
    opened = OpenUpstreamStream(
        response=httpx.Response(200, stream=LongStream(), request=req), leg=leg, provider=prov,
        cred={'id': 'c-long'}, gate=GateResult(True), resolved_bridge=rb, effective_tx=tx,
        issuer_id='l-long:c-long', attempts=(), known_secrets=(secret,),
    )

    from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, RequestEventCollector, bind_log_context
    collector = RequestEventCollector()

    async def consume():
        with bind_log_context(LogCorrelationContext(request_id=inbound.request_id), collector=collector):
            return b''.join([chunk async for chunk in iter_live_sse_stream(
                opened, inbound=inbound, selection=None, client_caps=resolve_client_capabilities('openai_responses'), sidecar=sidecar,
                db_path=db_path,
            )])

    with caplog.at_level('WARNING', logger='app.atoms.L3_protocol_bridge.stream_live_sse.atom'):
        raw = asyncio.run(consume())
    output = raw.decode()
    assert 'Reasoning retained' in output
    assert all(f'text-{n:03d}|' in output for n in range(120))
    assert output.count('event: error\n') == 1
    assert 'event: response.failed' not in output and 'response.completed' not in output
    terminal = json.loads(output.split('event: error\ndata: ', 1)[1])
    assert terminal['code'] == 'server_error' and terminal['message'].startswith('502 ')
    assert terminal['upstream_code'] == kind and cause in terminal['message']
    assert '[DONE]' not in output
    assert secret not in output and '[REDACTED]' in terminal['message']
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        diagnostics = get_request_diagnostics_bundle(conn, inbound.request_id)['diagnostics']
        detail = get_request_detail(conn, inbound.request_id)
    trace = next(event for event in diagnostics if event['event_code'] == 'NH_WIRE_ANOMALY')
    shape = trace['wire_shape'] if isinstance(trace['wire_shape'], dict) else json.loads(trace['wire_shape'])
    assert any('sequence' in json.dumps(warning).lower() for warning in shape['anomalies'])
    assert secret not in json.dumps(diagnostics)
    assert detail['outcome_category'] == 'final_error' and detail['total_tokens'] == 0 and detail['cost_vnd'] == 0


@pytest.mark.parametrize('tap', [False, True])
@pytest.mark.parametrize('committed', [False, True])
@pytest.mark.parametrize(('kind', 'status'), [
    ('authentication_error', 401), ('content_policy_violation', 400),
    ('insufficient_quota', 429), ('invalid_request_error', 400),
])
def test_partial_terminal_then_read_error_preserves_established_nontransient_cause(tap, kind, status, committed):
    import json
    from dataclasses import replace

    prov = {'id': 'p-partial', 'protocol': 'openai_responses'}
    leg = {'id': 'l-partial', 'provider_id': 'p-partial', 'model_id': 'gpt-5'}
    rb = resolve_leg_capabilities(prov, leg)
    inbound = adapt_inbound_request(
        endpoint_path='/v1/responses', headers={}, payload={'model': 'gpt-5', 'stream': True, 'input': 'hi'},
        client_id='cli-partial', request_id=f'req-partial-{tap}-{kind}',
    )
    tx = translate_request(
        inbound.original_payload, 'openai_responses', 'openai_responses', target_model='gpt-5',
        issuer_id='l-partial:c-partial', session_id=inbound.session_id,
    )
    if not tap:
        tx = replace(tx, tool_alias_map={'unused_alias': 'tool'})

    class PartialStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            if committed:
                yield b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","sequence_number":1,"output_index":0,"delta":"retained"}\n\n'
            yield f'event: error\ndata: {{"type":"error","code":"{kind}","message":"established cause"}}\n'.encode()
            raise httpx.ReadError('socket disconnected')

    opened = OpenUpstreamStream(
        response=httpx.Response(200, stream=PartialStream(), request=httpx.Request('POST', 'https://offline.invalid')),
        leg=leg, provider=prov, cred={'id': 'c-partial'}, gate=GateResult(True), resolved_bridge=rb,
        effective_tx=tx, issuer_id='l-partial:c-partial', attempts=(), known_secrets=(),
    )

    async def consume():
        return b''.join([chunk async for chunk in iter_live_sse_stream(
            opened, inbound=inbound, selection=None, client_caps=resolve_client_capabilities('openai_responses'), sidecar=None,
        )])

    if not committed:
        with pytest.raises(StreamPreByteFailure) as caught:
            asyncio.run(consume())
        assert caught.value.status_code == status
        assert caught.value.terminal_error['code'] == kind
        assert 'established cause' in str(caught.value)
        return
    raw = asyncio.run(consume()).decode()
    assert raw.count('event: error\n') == 1 and 'retained' in raw
    error = json.loads(raw.split('event: error\ndata: ', 1)[1])
    assert error['code'] != 'server_error' and error['message'].startswith(f'{status} ')
    assert 'established cause' in error['message']


class _LiveBudget:
    def __init__(self):
        self.left = 5
        self.attempt = 5
        self.byte_calls = self.deadlines = 0
        self.kinds = []
        self.outcomes = []

    def remaining(self):
        return self.left

    def attempt_remaining(self):
        return min(self.attempt, self.left)

    def upstream_byte(self):
        self.byte_calls += 1

    def semantic(self, kind):
        self.kinds.append(kind)

    def deadline_hit(self):
        self.deadlines += 1

    def finish(self, status, mode):
        self.outcomes.append((status, mode))


_TEXT = b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","output_index":0,"delta":"retained"}\n\n'
_BEAT = b'event: heartbeat\ndata: {"type":"heartbeat"}\n\n'
_BIG = b'event: response.created\ndata: {"type":"response.created","response":{"id":"r1","metadata":{"k":"' + b'x'*4500 + b'"}}}\n\n'


def _live_fixture(chunks, budget, tap=True):
    from dataclasses import replace

    class Stream(httpx.AsyncByteStream):
        async def __aiter__(self):
            async for chunk in chunks():
                yield chunk

    proto = 'openai_responses'
    prov = {'id': 'p', 'protocol': proto}
    leg = {'id': 'l', 'provider_id': 'p', 'model_id': 'gpt-5'}
    inbound = adapt_inbound_request(
        endpoint_path='/v1/responses', headers={}, payload={'model': 'gpt-5', 'stream': True, 'input': 'hi'},
        client_id='cli', request_id='req-live-deadline',
    )
    tx = translate_request(inbound.original_payload, proto, proto, target_model='gpt-5', issuer_id='l:c', session_id=inbound.session_id)
    if not tap:
        tx = replace(tx, tool_alias_map={'unused_alias': 'tool'})
    response = httpx.Response(200, stream=Stream(), request=httpx.Request('POST', 'https://offline.invalid'))
    opened = OpenUpstreamStream(
        response=response, leg=leg, provider=prov, cred={'id': 'c'}, gate=GateResult(True),
        resolved_bridge=resolve_leg_capabilities(prov, leg), effective_tx=tx, issuer_id='l:c', attempts=(), known_secrets=(),
    )
    return response, iter_live_sse_stream(
        opened, inbound=inbound, selection=None, client_caps=resolve_client_capabilities(proto), sidecar=None, continuity=budget,
    )


@pytest.mark.parametrize('tap', [True, False])
def test_live_deadline_observes_progress_before_first_yield_and_stops_stalled_read(tap):
    budget = _LiveBudget()

    async def chunks():
        yield _TEXT
        await asyncio.Event().wait()

    async def run():
        response, gen = _live_fixture(chunks, budget, tap)
        async with asyncio.timeout(2):
            first = await anext(gen)
            assert budget.kinds == ['text']
            budget.left = 0.02
            out = first + b''.join([part async for part in gen])
        assert b'retained' in out and out.count(b'event: error\n') == 1 and b'504 ' in out
        assert b'response.completed' not in out and b'[DONE]' not in out
        assert response.is_closed and budget.deadlines == 1 and budget.outcomes == [(504, 'live')]

    asyncio.run(run())


def test_live_deadline_after_oversize_prelude_and_heartbeats_rejects_late_content():
    budget = _LiveBudget()

    async def chunks():
        yield _BIG
        yield _BEAT
        budget.left = 0
        yield _TEXT

    async def run():
        response, gen = _live_fixture(chunks, budget)
        out = b''.join([part async for part in gen])
        assert out.startswith(_BIG) and b'retained' not in out and out.count(b'event: error\n') == 1
        assert response.is_closed and budget.kinds == [] and budget.byte_calls == 1
        assert budget.deadlines == 1 and budget.outcomes == [(504, 'live')]

    asyncio.run(run())


@pytest.mark.parametrize('global_expired', [False, True])
def test_live_deadline_before_first_yield_delegates_logging_to_bridge(global_expired):
    budget = _LiveBudget()

    async def chunks():
        budget.attempt = 0
        if global_expired:
            budget.left = 0
        yield _TEXT

    async def run():
        response, gen = _live_fixture(chunks, budget)
        with pytest.raises(StreamPreByteFailure) as err:
            await anext(gen)
        assert err.value.status_code == 504 and err.value.error_class == 'timeout'
        assert response.is_closed and budget.outcomes == budget.kinds == []
        assert budget.deadlines == 0  # Pre-byte expiry is classified by the executor.

    asyncio.run(run())
