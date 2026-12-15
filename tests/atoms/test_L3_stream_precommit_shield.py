"""Unit and end-to-end tests for L3_protocol_bridge/stream_precommit_shield."""
from __future__ import annotations

import asyncio
import json
import sqlite3

import httpx
import pytest
from protocol_bridge import translate_request

from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, RequestEventCollector, bind_log_context
from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider
from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle
from app.atoms.L1_persistence.repo_logs_metrics import get_request_detail
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import rebuild_snapshot_from_db
from app.atoms.L2_domain.capability_and_gate import GateResult
from app.atoms.L2_domain.error_script_custom_rules import clear_all_failure_streaks
from app.atoms.L2_domain.routing_overlay_view import CandidateLegDecision, RouteSelection
from app.atoms.L2_domain.stream_health_guard import (
    clear_stream_health_state,
    get_mid_stream_cooldown_until,
)
from app.atoms.L3_protocol_bridge.bridge_capability_resolver import (
    resolve_client_capabilities,
    resolve_leg_capabilities,
)
from app.atoms.L3_protocol_bridge.inbound_adapter import adapt_inbound_request
from app.atoms.L3_protocol_bridge.stream_and_response_bridge import bridge_proxy_request
from app.atoms.L3_protocol_bridge.stream_live_sse import iter_live_sse_stream
from app.atoms.L3_protocol_bridge.stream_log_flusher import StreamPreByteFailure
from app.atoms.L3_protocol_bridge.stream_precommit_shield import (
    EVENT_COMMIT,
    REASON_BOTH_LIMITS,
    REASON_BYTE_LIMIT,
    REASON_EOF_FLUSH,
    REASON_FRAME_LIMIT,
    REASON_NON_HOLDABLE,
    PreCommitSseShield,
)
from app.atoms.L3_protocol_bridge.stream_post_byte_outcome import finalize_post_byte_stream_outcome
from app.atoms.L3_protocol_bridge.stream_progress import semantic_kinds
from app.atoms.L3_protocol_bridge.upstream_exec_types import AttemptTrace, ExecutionOptions, OpenUpstreamStream


@pytest.fixture(autouse=True)
def _reset_ram_state():
    clear_stream_health_state()
    clear_all_failure_streaks()
    yield
    clear_stream_health_state()
    clear_all_failure_streaks()


def _xingchi_prelude_with_delta(delta_text: str) -> bytes:
    ev_frames = [
        ("response.created", {"type": "response.created", "sequence_number": 0, "response": {"id": "resp_x1", "model": "gpt-6.1-sol", "status": "in_progress"}}),
        ("response.in_progress", {"type": "response.in_progress", "sequence_number": 1, "response": {"id": "resp_x1", "model": "gpt-6.1-sol", "status": "in_progress"}}),
        ("response.output_item.added", {"type": "response.output_item.added", "sequence_number": 2, "output_index": 0, "item": {"id": "msg_0", "type": "message", "status": "in_progress", "role": "assistant", "content": []}}),
        ("response.content_part.added", {"type": "response.content_part.added", "sequence_number": 3, "item_id": "msg_0", "output_index": 0, "content_index": 0, "part": {"type": "output_text", "text": ""}}),
        ("response.output_text.delta", {"type": "response.output_text.delta", "sequence_number": 4, "item_id": "msg_0", "output_index": 0, "content_index": 0, "delta": delta_text}),
        ("response.output_text.done", {"type": "response.output_text.done", "sequence_number": 5, "item_id": "msg_0", "output_index": 0, "content_index": 0, "text": delta_text}),
        ("response.content_part.done", {"type": "response.content_part.done", "sequence_number": 6, "item_id": "msg_0", "output_index": 0, "content_index": 0, "part": {"type": "output_text", "text": delta_text}}),
        ("response.output_item.done", {"type": "response.output_item.done", "sequence_number": 7, "output_index": 0, "item": {"id": "msg_0", "type": "message", "status": "completed", "role": "assistant", "content": [{"type": "output_text", "text": delta_text}]}}),
    ]
    return b"".join(f"event: {ev}\ndata: {json.dumps(obj)}\n\n".encode("utf-8") for ev, obj in ev_frames)


def _make_responses_open_stream(
    sse_bytes: bytes, *, req_id: str, with_reserved_tool: bool = True, cred: dict | None = None, leg: dict | None = None
) -> tuple[OpenUpstreamStream, object]:
    prov = {"id": "prov-xing", "protocol": "openai_responses"}
    lg = leg or {"id": "XING-1", "provider_id": "prov-xing", "model_id": "gpt-6.1-sol", "error_script_preset": "standard"}
    rb = resolve_leg_capabilities(prov, lg)
    payload = {
        "model": "gpt-6.1-sol",
        "store": False,
        "stream": True,
        "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "hello"}]}],
    }
    if with_reserved_tool:
        payload["tools"] = [{"type": "function", "name": "web_search", "parameters": {"type": "object", "properties": {}}}]
    inbound = adapt_inbound_request(
        endpoint_path="/v1/responses", headers={}, payload=payload, client_id="cli-1", request_id=req_id,
    )
    tx = translate_request(
        inbound.original_payload, "openai_responses", "openai_responses",
        target_model="gpt-6.1-sol", issuer_id="XING-1:c1", session_id=inbound.session_id, capabilities=rb.capabilities,
    )
    req = httpx.Request("POST", "https://api.example-relay.invalid/v1/responses")
    lid = lg["id"] if isinstance(lg, dict) else lg.id
    att = AttemptTrace(attempt_no=1, leg_id=lid, provider_id=prov["id"], model_id="gpt-6.1-sol", status_code=200, stream=True)
    os_obj = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, content=sse_bytes, request=req),
        leg=lg, provider=prov, cred=cred or {"id": "c1", "key_generation": 1}, gate=GateResult(True),
        resolved_bridge=rb, effective_tx=tx, issuer_id="XING-1:c1", attempts=(att,), known_secrets=(),
    )
    return os_obj, inbound


def test_id479_xingchi_prelude_json_error_delta_held_prebyte_no_leak() -> None:
    err_json_delta = '{"error":{"message":"gpt-6.1-sol requires Responses for tool calls; this account only supports Chat Completions","type":"invalid_request_error"}}'
    failed_frame = (
        "event: response.failed\n"
        + "data: "
        + json.dumps({
            "type": "response.failed",
            "sequence_number": 8,
            "response": {
                "id": "resp_x1",
                "status": "failed",
                "output": [],
                "error": {"code": "upstream_error", "message": err_json_delta},
            },
        })
        + "\n\n"
    ).encode("utf-8")
    sse = _xingchi_prelude_with_delta(err_json_delta) + failed_frame

    for reserved_tool in (True, False):
        os_obj, inbound = _make_responses_open_stream(sse, req_id=f"req-479-{reserved_tool}", with_reserved_tool=reserved_tool)
        with pytest.raises(StreamPreByteFailure) as exc_info:
            asyncio.run(
                iter_live_sse_stream(
                    os_obj, inbound=inbound, selection=None,
                    client_caps=resolve_client_capabilities("openai_responses"), sidecar=None,
                ).__anext__()
            )
        assert exc_info.value.status_code == 502
        assert "this account only supports Chat Completions" in str(exc_info.value)
        assert exc_info.value.terminal_error is not None
        assert exc_info.value.terminal_error["code"] == "upstream_error"


def test_id376_empty_prelude_plus_codex_metadata_held_prebyte() -> None:
    codex_frames = (
        b'event: codex.rate_limits\ndata: {"type":"codex.rate_limits","remaining":99}\n\n'
        b'event: codex.response.metadata\ndata: {"type":"codex.response.metadata","region":"us"}\n\n'
        b'event: response.failed\ndata: {"type":"response.failed","sequence_number":8,"response":{"id":"resp_x1","status":"failed","output":[],"error":{"code":"invalid_request_error","message":"The encrypted content 38ef could not be verified."}}}\n\n'
    )
    sse = _xingchi_prelude_with_delta("") + codex_frames
    os_obj, inbound = _make_responses_open_stream(sse, req_id="req-376", with_reserved_tool=False)
    with pytest.raises(StreamPreByteFailure) as exc_info:
        asyncio.run(
            iter_live_sse_stream(
                os_obj, inbound=inbound, selection=None,
                client_caps=resolve_client_capabilities("openai_responses"), sidecar=None,
            ).__anext__()
        )
    assert "encrypted content" in str(exc_info.value).lower()


def test_healthy_stream_real_text_flushes_immediately_and_empty_200_flushes_on_eof() -> None:
    shield = PreCommitSseShield()
    f_created = b'event: response.created\ndata: {"type":"response.created","response":{"id":"r1"}}\n\n'
    f_delta = b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","delta":"hello "}\n\n'
    assert shield.accept(f_created) == b""
    assert not shield.committed and shield.buffered_count == 1
    out = shield.accept(f_delta)
    assert shield.committed and out == f_created + f_delta

    # Clean EOF with buffered-only lifecycle/JSON-like answer still flushes losslessly
    shield2 = PreCommitSseShield()
    f_json_ok = b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","delta":"{\\"code\\": 200}"}\n\n'
    assert shield2.accept(f_created) == b""
    assert shield2.accept(f_json_ok) == b""
    flushed = shield2.flush()
    assert flushed == f_created + f_json_ok and shield2.committed


def test_post_byte_midstream_drop_runs_custom_rule_metadata_and_burst_cooldown(tmp_path) -> None:
    db_path = tmp_path / "post_byte.db"
    init_database(db_path)
    with sqlite3.connect(db_path) as conn:
        create_provider(conn, {
            "id": "prov-xing", "name": "Xing", "prefix": "XING", "base_url": "https://api.example-relay.invalid",
            "protocol": "openai_responses", "auth_mode": "api_key", "billing_mode": "topup",
        })
        create_leg(conn, {
            "id": "XING-1", "provider_id": "prov-xing", "name": "XING-1", "model_id": "gpt-6.1-sol",
            "error_script_preset": "custom",
            "error_script": {
                "5xx": [{"action": "next_leg"}], "429": [{"action": "next_leg"}], "4xx": [{"action": "stop"}],
                "timeout": [{"action": "next_leg"}], "stream_error": [{"action": "stop"}],
                "key_exhausted": [{"action": "next_leg"}], "turn_limit": [{"action": "next_leg"}],
                "custom_rules": [{
                    "id": "cr-fwd", "name": "Forward Stream Cooldown", "status_codes": [502],
                    "body_pattern": "Unable to forward upstream stream",
                    "steps": [{"action": "cooldown_key", "seconds": 30}, {"action": "stop"}],
                }],
            },
        })
        cred = add_leg_credential(conn, "XING-1", {"id": "cred-x1", "label": "k1", "secret": "sk-test-xing-1", "cred_type": "api_key"})
        conn.commit()
    snap = rebuild_snapshot_from_db(sqlite3.connect(db_path))
    lg_snap = snap.legs_by_id["XING-1"]
    cred_snap = lg_snap.credentials[0]

    # Real reasoning delta commits stream, then mid-stream response.failed drops it
    mid_drop_sse = (
        _xingchi_prelude_with_delta("")
        + b'event: response.reasoning_summary_text.delta\ndata: {"type":"response.reasoning_summary_text.delta","sequence_number":8,"output_index":1,"delta":"thinking step 1"}\n\n'
        + b'event: response.failed\ndata: {"type":"response.failed","sequence_number":9,"response":{"id":"resp_x1","status":"failed","output":[],"error":{"code":"upstream_error","message":"Unable to forward upstream stream"}}}\n\n'
    )
    os_obj, inbound = _make_responses_open_stream(
        mid_drop_sse, req_id="req-postbyte-1", with_reserved_tool=True, cred=cred_snap, leg=lg_snap,
    )

    async def _run() -> bytes:
        with bind_log_context(LogCorrelationContext(request_id="req-postbyte-1", trace_id="trc-pb-1"), collector=RequestEventCollector()):
            gen = iter_live_sse_stream(
                os_obj, inbound=inbound, selection=None,
                client_caps=resolve_client_capabilities("openai_responses"), sidecar=None, db_path=db_path,
            )
            return b"".join([ch async for ch in gen])

    out = asyncio.run(_run())
    assert b"thinking step 1" in out
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det = get_request_detail(rconn, "req-postbyte-1")
        bundle = get_request_diagnostics_bundle(rconn, "req-postbyte-1")
        c_row = rconn.execute("SELECT status, cooldown_until FROM leg_credentials WHERE id = ?", (cred["id"],)).fetchone()
    assert det is not None and det["status_code"] == 502 and det["final_error_class"] == "stream_error"
    att = det["attempts"][0]
    assert att["script_action"] == "stop"
    assert att["error_code"] == "upstream_error"
    assert att.get("error_wire_shape_json")
    assert bundle["attempts"][0]["error_wire_shape"] is not None
    assert c_row["status"] == "cooldown" and float(c_row["cooldown_until"]) > 0.0
    wt = next(e for e in bundle["diagnostics"] if e["event_code"] == "NH_WIRE_TRACE")
    ws = wt["wire_shape"] if isinstance(wt["wire_shape"], dict) else json.loads(wt["wire_shape"])
    assert ws["ok"] is True
    assert ws["stages"]["upstream_res"]["error_wire_shape"] is not None

    # 2 more mid-stream failures trip adaptive burst cooldown (threshold=3) and emit NH_STREAM_BURST_COOLDOWN
    col = RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-burst-3", trace_id="trc-b3"), collector=col):
        finalize_post_byte_stream_outcome(
            os_obj, session_id="s1", turn_id="t1", turn_source="test", db_path=None,
            stream_ok=False, err_cls="stream_error",
            terminal_error={"code": "upstream_error", "message": "Unable to forward upstream stream"},
            err_msg="Unable to forward upstream stream",
        )
        finalize_post_byte_stream_outcome(
            os_obj, session_id="s1", turn_id="t1", turn_source="test", db_path=None,
            stream_ok=False, err_cls="stream_error",
            terminal_error={"code": "upstream_error", "message": "Unable to forward upstream stream"},
            err_msg="Unable to forward upstream stream",
        )
    assert get_mid_stream_cooldown_until("XING-1", cred["id"]) > 0.0
    evs = col.drain_with_cap_summary()
    assert any(e["event_code"] == "NH_STREAM_BURST_COOLDOWN" and e["severity"] == "WARNING" for e in evs)


def test_e2e_bridge_prebyte_xingchi_response_failed_fails_over_to_fan1(tmp_path) -> None:
    db_path = tmp_path / "e2e_failover.db"
    init_database(db_path)
    with sqlite3.connect(db_path) as conn:
        create_provider(conn, {
            "id": "prov-xing", "name": "Xing", "prefix": "XING", "base_url": "https://xing.example.com",
            "protocol": "openai_responses", "auth_mode": "api_key", "billing_mode": "topup",
        })
        create_provider(conn, {
            "id": "prov-fan", "name": "Fan", "prefix": "FAN", "base_url": "https://fan.example.com",
            "protocol": "openai_responses", "auth_mode": "api_key", "billing_mode": "topup",
        })
        create_leg(conn, {"id": "XING-1", "provider_id": "prov-xing", "name": "XING-1", "model_id": "gpt-6.1-sol", "error_script_preset": "standard"})
        create_leg(conn, {"id": "FAN-1", "provider_id": "prov-fan", "name": "FAN-1", "model_id": "gpt-6.1-sol", "error_script_preset": "standard"})
        add_leg_credential(conn, "XING-1", {"id": "cred-x1", "label": "x1", "secret": "sk-xing-1"})
        add_leg_credential(conn, "FAN-1", {"id": "cred-f1", "label": "f1", "secret": "sk-fan-1"})
        conn.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-1', 'T1', 0, 1.0, 1.0)")
        conn.execute("INSERT INTO template_legs (template_id, leg_id, position) VALUES ('tpl-1', 'XING-1', 0), ('tpl-1', 'FAN-1', 1)")
        conn.execute(
            "INSERT INTO clients (id, name, token_hash, token_ciphertext, token_masked, enabled, created_at, updated_at) "
            "VALUES ('cli-1', 'bao-cao', 'h1', 'ct1', 'sk-c...1', 1, 1.0, 1.0)"
        )
        conn.execute("INSERT INTO client_assignments (client_id, request_type, template_id) VALUES ('cli-1', 'TEXT_TOOL', 'tpl-1')")
        conn.commit()
    snap = rebuild_snapshot_from_db(sqlite3.connect(db_path))
    cli = snap.clients_by_id["cli-1"]

    err_json_delta = '{"error":{"message":"gpt-6.1-sol requires Responses for tool calls; this account only supports Chat Completions","type":"invalid_request_error"}}'
    xing_sse = _xingchi_prelude_with_delta(err_json_delta) + (
        "event: response.failed\n"
        + "data: "
        + json.dumps({
            "type": "response.failed", "sequence_number": 8,
            "response": {"id": "resp_x", "status": "failed", "output": [], "error": {"code": "invalid_request_error", "message": err_json_delta}},
        })
        + "\n\n"
    ).encode("utf-8")
    fan_sse = (
        b'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"resp_f1","model":"gpt-6.1-sol","status":"in_progress"}}\n\n'
        b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","sequence_number":1,"output_index":0,"delta":"Recovered from FAN-1"}\n\n'
        b'event: response.completed\ndata: {"type":"response.completed","sequence_number":2,"response":{"id":"resp_f1","model":"gpt-6.1-sol","status":"completed","output":[{"id":"m1","type":"message","role":"assistant","content":[{"type":"output_text","text":"Recovered from FAN-1"}]}],"usage":{"input_tokens":10,"output_tokens":4}}}\n\n'
    )
    calls: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host)
        if request.url.host == "xing.example.com":
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=xing_sse, request=request)
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=fan_sse, request=request)

    payload = {
        "model": "gpt-6.1-sol", "store": False, "stream": True,
        "tools": [{"type": "function", "name": "web_search", "parameters": {"type": "object", "properties": {}}}],
        "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "check"}]}],
    }

    async def _run() -> tuple[int, str]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as hc:
            res = await bridge_proxy_request(
                endpoint_path="/v1/responses", headers={}, payload=payload, client=cli, snapshot=snap,
                request_id="req-e2e-failover", db_path=db_path, http_client=hc,
                options=ExecutionOptions(db_path=db_path, ssrf_resolve_dns=False, pin_dns_ip=False),
            )
            assert res.ok and res.status_code == 200 and res.stream_iter is not None
            body = b"".join([ch async for ch in res.stream_iter]).decode("utf-8")
            return res.status_code, body

    st, body = asyncio.run(_run())
    assert st == 200
    assert "Recovered from FAN-1" in body
    assert "Chat Completions" not in body
    assert calls == ["xing.example.com", "xing.example.com", "fan.example.com"]
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det = get_request_detail(rconn, "req-e2e-failover")
    assert det is not None and det["outcome_category"] == "recovered" and det["leg_id"] == "FAN-1"
    assert len(det["attempts"]) == 3
    assert det["attempts"][0]["error_class"] == "5xx"
    assert det["attempts"][0]["error_code"] == "invalid_request_error"
    assert det["attempts"][0]["script_action"] == "retry"
    assert det["attempts"][1]["script_action"] == "next_leg"
    assert det["attempts"][2]["leg_id"] == "FAN-1" and det["attempts"][2]["status_code"] == 200


def test_precommit_shield_ignores_unlimited_keepalive_and_heartbeat_without_exhausting_cap() -> None:
    shield = PreCommitSseShield(max_frames=16, max_bytes=4096)
    f_created = b'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"r_hb"}}\n\n'
    f_ping = b'event: ping\ndata: {"type": "ping"}\n\n'
    f_hb_1 = b'event: keepalive\ndata: {"type":"keepalive","sequence_number":1}\n\n'
    f_hb_2 = b'event: heartbeat\ndata: {"type":"heartbeat"}\n\n'
    f_comment = b": keepalive\n\n"
    f_delta = b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","sequence_number":2,"delta":"ok"}\n\n'

    assert shield.accept(f_created) == b""
    assert shield.accept(f_ping) == b""
    assert shield.buffered_count == 2  # Anthropic ping IS buffered to preserve exact tap-mode bytes
    for i in range(25):
        hb = f_hb_1 if i % 3 == 0 else (f_hb_2 if i % 3 == 1 else f_comment)
        assert shield.accept(hb) == b""
        assert not shield.committed
        assert shield.buffered_count == 2

    # Once committed on real content, buffered frames including ping flush byte-exact and subsequent heartbeats pass through
    flushed = shield.accept(f_delta)
    assert shield.committed and flushed == f_created + f_ping + f_delta
    assert shield.accept(f_hb_1) == f_hb_1

    # Live SSE stream: prelude + 25 keepalives + response.failed must remain pre-byte -> StreamPreByteFailure
    sse_fail = _xingchi_prelude_with_delta("") + (f_hb_1 * 25) + (
        b'event: response.failed\ndata: {"type":"response.failed","sequence_number":30,"response":{"id":"r_hb","status":"failed","output":[],"error":{"code":"upstream_error","message":"Unable to forward upstream stream"}}}\n\n'
    )
    os_obj, inbound = _make_responses_open_stream(sse_fail, req_id="req-hb-prebyte", with_reserved_tool=False)
    with pytest.raises(StreamPreByteFailure):
        asyncio.run(
            iter_live_sse_stream(
                os_obj, inbound=inbound, selection=None,
                client_caps=resolve_client_capabilities("openai_responses"), sidecar=None,
            ).__anext__()
        )


def test_finalize_post_byte_duration_aware_recovery_respects_60s_threshold() -> None:
    os_obj, _ = _make_responses_open_stream(b"", req_id="req-dur-rec", with_reserved_tool=False)
    finalize_post_byte_stream_outcome(
        os_obj, session_id="s1", turn_id="t1", turn_source="test", db_path=None,
        stream_ok=False, err_cls="stream_error", terminal_error={"code": "upstream_error", "message": "drop"}, err_msg="drop",
        ts=100.0,
    )
    finalize_post_byte_stream_outcome(
        os_obj, session_id="s1", turn_id="t1", turn_source="test", db_path=None,
        stream_ok=False, err_cls="stream_error", terminal_error={"code": "upstream_error", "message": "drop"}, err_msg="drop",
        ts=390.0,
    )
    # Fast 10s + 12s (only 2) stream_ok calls do NOT erase prior 2 drops
    finalize_post_byte_stream_outcome(
        os_obj, session_id="s1", turn_id="t1", turn_source="test", db_path=None,
        stream_ok=True, duration_s=10.0, ts=410.0,
    )
    finalize_post_byte_stream_outcome(
        os_obj, session_id="s1", turn_id="t1", turn_source="test", db_path=None,
        stream_ok=True, duration_s=12.0, ts=420.0,
    )
    assert get_mid_stream_cooldown_until("XING-1", "c1", now=420.0) == 0.0
    finalize_post_byte_stream_outcome(
        os_obj, session_id="s1", turn_id="t1", turn_source="test", db_path=None,
        stream_ok=False, err_cls="stream_error", terminal_error={"code": "upstream_error", "message": "drop"}, err_msg="drop",
        ts=680.0,
    )
    assert get_mid_stream_cooldown_until("XING-1", "c1", now=700.0) == 725.0
    # Sustained >= 60s stream_ok clears burst cooldown & history
    finalize_post_byte_stream_outcome(
        os_obj, session_id="s1", turn_id="t1", turn_source="test", db_path=None,
        stream_ok=True, duration_s=65.0, ts=710.0,
    )
    assert get_mid_stream_cooldown_until("XING-1", "c1", now=710.0) == 0.0


_F_CREATED = b'event: response.created\ndata: {"type":"response.created","response":{"id":"r1"}}\n\n'
_F_CODEX_META = b'event: codex.rate_limits\ndata: {"type":"codex.rate_limits","remaining":9}\n\n'
_F_TEXT_DELTA = b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","delta":"hello"}\n\n'


def test_precommit_commit_telemetry_reports_reason_counts_and_event_types() -> None:
    col = RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-tel-1", trace_id="trc-tel-1"), collector=col):
        shield = PreCommitSseShield(tap_mode=True)
        assert shield.accept(_F_CREATED) == b""
        assert shield.accept(_F_CODEX_META) == b""
        out = shield.accept(_F_TEXT_DELTA)
    assert out == _F_CREATED + _F_CODEX_META + _F_TEXT_DELTA
    evs = col.drain_with_cap_summary()
    assert [e["event_code"] for e in evs] == [EVENT_COMMIT]
    ev = evs[0]
    assert (ev["severity"], ev["category"], ev["source"]) == ("INFO", "stream_lifecycle", "stream_precommit_shield")
    assert ev["field"] == "commit_reason" and ev["request_id"] == "req-tel-1"
    c = ev["context"]
    assert (c["commit_reason"], c["tap_mode"]) == (REASON_NON_HOLDABLE, True)
    assert (c["buffered_frames"], c["released_frames"]) == (2, 3)
    assert c["buffered_bytes"] == len(_F_CREATED) + len(_F_CODEX_META)
    assert c["released_bytes"] == len(out)
    assert c["held_event_types"] == ["response.created", "codex.rate_limits"]
    assert c["trigger_event_types"] == ["response.output_text.delta"]
    assert "hello" not in json.dumps(ev)


def test_precommit_commit_telemetry_reports_limit_and_eof_reasons() -> None:
    big = b'event: response.created\ndata: {"type":"response.created","pad":"' + b"x" * 80 + b'"}\n\n'
    col = RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-tel-2", trace_id="trc-tel-2"), collector=col):
        frame_lim = PreCommitSseShield(max_frames=1)
        assert frame_lim.accept(_F_CREATED) == b""
        assert frame_lim.accept(_F_CREATED) == _F_CREATED + _F_CREATED
        both = PreCommitSseShield(max_frames=1, max_bytes=len(_F_CREATED) + len(big) - 1)
        assert both.accept(_F_CREATED) == b""
        assert both.accept(big) == _F_CREATED + big
        byte_lim = PreCommitSseShield(max_bytes=64)
        assert byte_lim.accept(big) == big
        eof = PreCommitSseShield()
        assert eof.accept(_F_CREATED) == b""
        assert eof.flush() == _F_CREATED
    reasons = [e["context"]["commit_reason"] for e in col.drain_with_cap_summary()]
    assert reasons == [REASON_FRAME_LIMIT, REASON_BOTH_LIMITS, REASON_BYTE_LIMIT, REASON_EOF_FLUSH]


def test_precommit_commit_telemetry_never_changes_released_bytes() -> None:
    def _drain(col: RequestEventCollector | None) -> bytes:
        def _go() -> bytes:
            shield = PreCommitSseShield()
            return b"".join(shield.accept(f) for f in (_F_CREATED, _F_CODEX_META, _F_TEXT_DELTA)) + shield.flush()

        if col is None:
            return _go()
        with bind_log_context(LogCorrelationContext(request_id="req-tel-3", trace_id="trc-tel-3"), collector=col):
            return _go()

    baseline = _drain(None)
    assert baseline == _F_CREATED + _F_CODEX_META + _F_TEXT_DELTA
    assert _drain(RequestEventCollector()) == baseline
    assert _drain(RequestEventCollector(max_events=1, reserve_error_slots=1)) == baseline


def test_precommit_commit_telemetry_survives_late_eof_flush_and_skips_discard() -> None:
    col = RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-tel-4", trace_id="trc-tel-4"), collector=col):
        late = PreCommitSseShield()
        assert late.accept(_F_CREATED) == b""
        dropped = PreCommitSseShield()
        assert dropped.accept(_F_CREATED) == b""
        dropped.discard()
    # A late EOF flush runs outside the owning request context and must still report exactly once.
    assert late.flush() == _F_CREATED
    assert late.flush() == b""
    evs = col.drain_with_cap_summary()
    assert [e["event_code"] for e in evs] == [EVENT_COMMIT]
    assert evs[0]["context"]["commit_reason"] == REASON_EOF_FLUSH and evs[0]["request_id"] == "req-tel-4"


def test_precommit_shield_preserves_multibyte_utf8_bytes_split_mid_character() -> None:
    text = "xin chào buổi sáng"
    frame = b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","delta":"' + text.encode("utf-8") + b'"}\n\n'
    cut = frame.index("à".encode("utf-8")) + 1
    col = RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-tel-5", trace_id="trc-tel-5"), collector=col):
        shield = PreCommitSseShield()
        out = shield.accept(frame[:cut]) + shield.accept(frame[cut:])
    assert out == frame and text.encode("utf-8") in out
    assert [e["event_code"] for e in col.drain_with_cap_summary()] == [EVENT_COMMIT]


def _make_live_open_stream(sse_bytes: bytes, *, src_proto: str, up_proto: str, req_id: str) -> tuple[object, object]:
    prov = {"id": "prov-live", "protocol": up_proto}
    lg = {"id": "LIVE-1", "provider_id": "prov-live", "model_id": "m-1", "error_script_preset": "standard"}
    rb = resolve_leg_capabilities(prov, lg)
    payload = {"model": "m-1", "messages": [{"role": "user", "content": "hi"}], "stream": True}
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={}, payload=payload, client_id="cli-1", request_id=req_id,
    )
    tx = translate_request(
        inbound.original_payload, src_proto, up_proto, target_model="m-1", issuer_id="LIVE-1:c1",
        session_id=inbound.session_id, stream=True,
    )
    req = httpx.Request("POST", "https://live.example.com/v1/x")
    os_obj = OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, content=sse_bytes, request=req),
        leg=lg, provider=prov, cred={"id": "c1", "key_generation": 1}, gate=GateResult(True),
        resolved_bridge=rb, effective_tx=tx, issuer_id="LIVE-1:c1", attempts=(), known_secrets=(),
    )
    return os_obj, inbound


def _collect_live_commit_events(os_obj: object, inbound: object, *, req_id: str) -> tuple[bytes, list[dict]]:
    col = RequestEventCollector()

    async def _run() -> bytes:
        with bind_log_context(LogCorrelationContext(request_id=req_id, trace_id=f"trc-{req_id}"), collector=col):
            gen = iter_live_sse_stream(
                os_obj, inbound=inbound, selection=None, client_caps=resolve_client_capabilities("openai"), sidecar=None,
            )
            return b"".join([ch async for ch in gen])

    out = asyncio.run(_run())
    return out, [e for e in col.drain_with_cap_summary() if e["event_code"] == EVENT_COMMIT]


def test_live_sse_commit_telemetry_labels_tap_and_translating_modes() -> None:
    tap_sse = (
        b'data: {"id":"1","object":"chat.completion.chunk","model":"m-1","choices":[{"index":0,"delta":{"role":"assistant"}}]}\n\n'
        b'data: {"id":"1","object":"chat.completion.chunk","model":"m-1","choices":[{"index":0,"delta":{"content":"ok"},"finish_reason":"stop"}]}\n\n'
        b"data: [DONE]\n\n"
    )
    os_tap, inb_tap = _make_live_open_stream(tap_sse, src_proto="openai", up_proto="openai", req_id="req-tap-live")
    out_tap, ev_tap = _collect_live_commit_events(os_tap, inb_tap, req_id="req-tap-live")
    assert b'"role":"assistant"' in out_tap and len(ev_tap) == 1
    assert ev_tap[0]["context"]["tap_mode"] is True
    assert ev_tap[0]["context"]["commit_reason"] == REASON_NON_HOLDABLE

    gem_sse = (
        b'data: {"candidates":[{"index":0,"content":{"role":"model","parts":[{"text":"ok"}]},"finishReason":"STOP"}],'
        b'"usageMetadata":{"promptTokenCount":5,"candidatesTokenCount":2,"totalTokenCount":7}}\n\n'
    )
    os_tr, inb_tr = _make_live_open_stream(gem_sse, src_proto="openai", up_proto="gemini_v1beta", req_id="req-tr-live")
    out_tr, ev_tr = _collect_live_commit_events(os_tr, inb_tr, req_id="req-tr-live")
    assert b'"content": "ok"' in out_tr and len(ev_tr) == 1
    assert ev_tr[0]["context"]["tap_mode"] is False


def test_commit_telemetry_keeps_owner_when_flushed_under_foreign_context() -> None:
    owner, foreign = RequestEventCollector(), RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-owner", trace_id="trc-owner"), collector=owner):
        shield = PreCommitSseShield()
        assert shield.accept(_F_CREATED) == b""
    with bind_log_context(LogCorrelationContext(request_id="req-foreign"), collector=foreign):
        assert shield.flush() == _F_CREATED
        assert shield.flush() == b""
    events = owner.snapshot()
    assert len(events) == 1 and events[0]["request_id"] == "req-owner"
    assert events[0]["trace_id"] == "trc-owner"
    assert events[0]["context"]["commit_reason"] == REASON_EOF_FLUSH
    assert foreign.snapshot() == []


@pytest.mark.parametrize("bad_type", [{"private_note": "synthetic private content"}, "private " * 1000, ["private"], 42])
def test_live_commit_telemetry_does_not_log_arbitrary_upstream_types(bad_type) -> None:
    obj = {"id": "1", "object": "chat.completion.chunk", "model": "m-1", "type": bad_type,
           "choices": [{"index": 0, "delta": {"content": "ok"}, "finish_reason": "stop"}]}
    sse = b"data: " + json.dumps(obj).encode() + b"\n\ndata: [DONE]\n\n"
    os_obj, inbound = _make_live_open_stream(sse, src_proto="openai", up_proto="openai", req_id="req-private")
    out, events = _collect_live_commit_events(os_obj, inbound, req_id="req-private")
    assert out == sse
    assert len(events) == 1
    assert events[0]["context"]["trigger_event_types"] == ["unknown"]
    assert "private" not in json.dumps(events[0]["context"])


def test_precommit_shield_holds_responsesapi_websocket_timing_until_real_delta() -> None:
    shield = PreCommitSseShield(max_frames=16, max_bytes=4096)
    f_created = b'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"r_ws"}}\n\n'
    f_ws_timing = (
        b'event: responsesapi.websocket_timing\n'
        b'data: {"type":"responsesapi.websocket_timing","timing_metrics":{"timing_scope":"response","server_timing_total_ms":12}}\n\n'
    )
    f_delta = b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","sequence_number":1,"delta":"hi"}\n\n'
    assert shield.accept(f_created) == b""
    assert shield.accept(f_ws_timing) == b""
    assert not shield.committed
    assert shield.buffered_count == 2
    flushed = shield.accept(f_delta)
    assert shield.committed
    assert flushed == f_created + f_ws_timing + f_delta


@pytest.mark.parametrize('payload', [
    {}, {'usage': {'prompt_tokens': 1}}, {'usageMetadata': {'promptTokenCount': 1}},
    {'type': 'response.refusal.delta', 'delta': ' '},
    {'type': 'response.function_call_arguments.delta', 'delta': ''},
    {'type': 'response.reasoning_summary_text.done', 'text': ''},
    {'type': 'content_block_delta', 'delta': {'type': 'input_json_delta', 'partial_json': ''}},
])
def test_empty_metadata_is_held_without_losing_the_successful_prelude(payload):
    frame = f'data: {json.dumps(payload)}\n\n'.encode()
    shield = PreCommitSseShield()
    assert semantic_kinds([frame.decode()]) == ()
    assert shield.accept(frame) == b'' and not shield.committed
    assert shield.accept(_F_TEXT_DELTA) == frame + _F_TEXT_DELTA


@pytest.mark.parametrize('payload,kind', [
    ({'type': 'response.output_item.added', 'item': {'type': 'computer_call'}}, 'tool'),
    ({'type': 'response.output_item.added', 'item': {'type': 'custom_tool_call'}}, 'tool'),
    ({'type': 'response.output_item.done', 'item': {'type': 'function_call', 'arguments': '{}'}}, 'tool'),
    ({'type': 'content_block_start', 'content_block': {'type': 'text', 'text': 'start'}}, 'text'),
    ({'type': 'content_block_start', 'content_block': {'type': 'thinking', 'thinking': 'start'}}, 'reasoning'),
])
def test_tool_and_content_starts_release_and_report_semantic_progress(payload, kind):
    frame = f'data: {json.dumps(payload)}\n\n'.encode()
    shield = PreCommitSseShield()
    assert shield.accept(_F_CREATED) == b''
    assert shield.accept(frame) == _F_CREATED + frame
    assert semantic_kinds([frame.decode()]) == (kind,)
