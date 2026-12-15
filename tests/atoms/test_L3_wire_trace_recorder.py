"""Unit tests for L3_protocol_bridge/wire_trace_recorder (Atom #100)."""
from __future__ import annotations

import json

from app.atoms.L0_foundation.log_correlation import (
    LogCorrelationContext,
    RequestEventCollector,
    bind_log_context,
)
from app.atoms.L3_protocol_bridge.wire_trace_recorder import (
    build_wire_trace_payload,
    classify_error_stage,
    record_wire_trace_event,
)


def test_classify_error_stage_covers_all_sources() -> None:
    assert classify_error_stage(outcome_category="gate_blocked_all", status_code=503)["code"] == "routing_gate"
    assert classify_error_stage(outcome_category="unassigned_type", status_code=422)["code"] == "unassigned_type"
    assert classify_error_stage(outcome_category="client_disabled", status_code=403)["code"] == "client_disabled"
    assert classify_error_stage(outcome_category="client_4xx", status_code=400)["code"] == "client_inbound"
    assert classify_error_stage(outcome_category="final_error", status_code=499, error_class="client_disconnected")["code"] == "client_disconnect"
    assert classify_error_stage(outcome_category="final_error", status_code=502, error_class="ssrf_blocked")["code"] == "ssrf_guard"
    assert classify_error_stage(
        outcome_category="final_error", status_code=502, error_class="5xx",
        attempts=[{"attempt_kind": "upstream_call", "error_code": "dns_resolution_failed"}],
    ) == {"code": "upstream_dns", "label": "Lỗi phân giải DNS", "source": "upstream_network"}
    assert classify_error_stage(
        outcome_category="final_error", status_code=502, error_class="ssrf_blocked",
        attempts=[{"attempt_kind": "upstream_call", "error_code": "dns_resolution_failed"}],
    )["code"] == "upstream_dns"
    assert classify_error_stage(
        outcome_category="final_error", status_code=502, error_class="ssrf_blocked",
        attempts=[{"attempt_kind": "upstream_call", "error_code": "blocked_ip"}],
    )["code"] == "ssrf_guard"

    t_pre = classify_error_stage(outcome_category="final_error", status_code=504, error_class="timeout", stream_started=False)
    t_mid = classify_error_stage(outcome_category="final_error", status_code=504, error_class="timeout", stream_started=True)
    assert t_pre["code"] == "upstream_timeout_pre_byte" and t_pre["source"] == "upstream_timeout"
    assert t_mid["code"] == "upstream_timeout_mid_stream" and t_mid["source"] == "upstream_stream"

    s_pre = classify_error_stage(outcome_category="final_error", status_code=502, error_class="stream_error", stream_started=False)
    s_mid = classify_error_stage(outcome_category="final_error", status_code=502, error_class="stream_error", stream_started=True)
    assert s_pre["code"] == "upstream_pre_byte_stream"
    assert s_mid["code"] == "upstream_mid_stream"

    assert classify_error_stage(outcome_category="final_error", status_code=429, error_class="429")["code"] == "upstream_429"
    assert classify_error_stage(outcome_category="final_error", status_code=400, error_class="turn_limit")["code"] == "upstream_turn_limit"
    assert classify_error_stage(
        outcome_category="final_error", status_code=400, error_class="429",
        attempts=[{"attempt_kind": "upstream_call", "error_code": "turn_limit_reached"}],
    )["code"] == "upstream_turn_limit"
    assert classify_error_stage(
        outcome_category="gate_blocked_all", status_code=503,
        attempts=[{"attempt_kind": "gate_blocked", "gate_reason": "Hết lượt prompt Leg (18/20, xoay ở 18)"}],
    )["code"] == "routing_turn_limit"
    assert classify_error_stage(
        outcome_category="client_4xx", status_code=400, error_class="turn_limit",
        attempts=[{"attempt_kind": "upstream_call", "error_code": "turn_limit_reached"}],
    )["code"] == "upstream_turn_limit"
    assert classify_error_stage(
        outcome_category="client_4xx", status_code=400, error_class="turn_limit",
        attempts=[{"attempt_kind": "gate_blocked", "gate_reason": "Hết lượt prompt Provider (18/20, xoay ở 18)"}],
    )["code"] == "routing_turn_limit"
    # Prior gate_blocked turn-limit attempt must NOT misclassify a later upstream 4xx call as upstream_turn_limit (INV-20261129-002)
    assert classify_error_stage(
        outcome_category="client_4xx", status_code=404, error_class="4xx",
        attempts=[
            {"attempt_kind": "gate_blocked", "gate_reason": "Hết lượt phiên Provider (104/105, xoay ở 104)"},
            {"attempt_kind": "upstream_call", "status_code": 404, "error_class": "4xx", "error_code": ""},
        ],
    )["code"] == "client_inbound"
    assert classify_error_stage(
        outcome_category="final_error", status_code=404, error_class="4xx",
        attempts=[
            {"attempt_kind": "gate_blocked", "gate_reason": "Hết lượt phiên Provider (104/105, xoay ở 104)"},
            {"attempt_kind": "upstream_call", "status_code": 404, "error_class": "4xx", "error_code": ""},
        ],
    )["code"] == "upstream_http_4xx"
    assert classify_error_stage(outcome_category="recovered", status_code=200)["code"] == "recovered"
    assert classify_error_stage(outcome_category="success", status_code=200)["code"] == "ok"
    assert classify_error_stage(outcome_category="final_error", status_code=502, error_class="5xx")["code"] == "upstream_http_5xx"
    assert classify_error_stage(outcome_category="final_error", status_code=400, error_class="4xx")["code"] == "upstream_http_4xx"


def test_buffer_time_limit_uses_last_dispatched_code_without_inferring_upstream_timeout():
    from types import SimpleNamespace

    limit = SimpleNamespace(attempt_kind='upstream_call', error_code='buffer_time_limit', status_code=504)
    gate = {'attempt_kind': 'gate_blocked'}
    timeout = {'attempt_kind': 'upstream_call', 'error_code': 'read_timeout'}
    for frames in (0, 2186):
        col = RequestEventCollector()
        with bind_log_context(LogCorrelationContext(request_id='req-buffer'), collector=col):
            trace = record_wire_trace_event(
                is_stream=True, stream_started=False, outcome_category='final_error', status_code=504,
                error_class='5xx', attempts=[timeout, limit, gate],
                stream_wire_trace={'upstream_stream': {'frame_count': frames, 'terminal_seen': False}},
            )
        event, = col.snapshot()
        assert event['field'] == trace['error_stage']['code'] == 'buffer_time_limit'
        assert trace['error_stage']['source'] == 'router_buffer'
        assert 'bộ đệm' in event['message_redacted'] and 'chờ byte đầu' not in event['message_redacted']
        assert trace['stages']['upstream_res']['frame_count'] == frames
    for started, kind in ((False, 'upstream_timeout_pre_byte'), (True, 'upstream_timeout_mid_stream')):
        assert classify_error_stage(outcome_category='final_error', status_code=504, stream_started=started,
                                    attempts=[limit, timeout])['code'] == kind
    assert classify_error_stage(outcome_category='recovered', status_code=200, attempts=[limit])['code'] == 'recovered'
    assert classify_error_stage(outcome_category='final_error', status_code=499, attempts=[limit])['code'] == 'client_disconnect'
    assert classify_error_stage(outcome_category='final_error', status_code=504,
                                attempts=[dict(gate, error_code='buffer_time_limit')])['code'] == 'upstream_timeout_pre_byte'


def test_build_and_record_wire_trace_info_vs_anomaly_and_zero_content() -> None:
    prompt_canary = "SUPER_SECRET_PROMPT_TEXT_ABC"
    secret_canary = "sk-live-secret-999888"

    col_ok = RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-wt-ok", trace_id="trc-wt-ok"), collector=col_ok):
        res_ok = record_wire_trace_event(
            src_proto="openai",
            dst_proto="openai",
            is_stream=False,
            client_req_payload={"model": "gpt-4o", "messages": [{"role": "user", "content": f"{prompt_canary} {secret_canary}"}]},
            upstream_req_payload={"model": "gpt-4o", "messages": [{"role": "user", "content": prompt_canary}]},
            upstream_res_payload={
                "id": "chatcmpl-1",
                "model": "gpt-4o",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": prompt_canary}, "finish_reason": "stop"}],
            },
            client_res_payload={
                "id": "chatcmpl-1",
                "model": "gpt-4o",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": secret_canary}, "finish_reason": "stop"}],
            },
            outcome_category="success",
            status_code=200,
            known_secrets=(secret_canary,),
        )
    evs_ok = col_ok.drain_with_cap_summary()
    assert len(evs_ok) == 1
    assert evs_ok[0]["event_code"] == "NH_WIRE_TRACE"
    assert evs_ok[0]["severity"] == "INFO"
    assert evs_ok[0]["category"] == "wire_trace"
    assert res_ok["ok"] is True and res_ok["anomalies"] == []
    dumped_ok = json.dumps(evs_ok)
    assert prompt_canary not in dumped_ok
    assert secret_canary not in dumped_ok

    col_anom = RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-wt-anom", trace_id="trc-wt-anom"), collector=col_anom):
        res_anom = record_wire_trace_event(
            src_proto="openai",
            dst_proto="anthropic",
            is_stream=True,
            stream_started=True,
            stream_wire_trace={
                "upstream_stream": {"protocol": "anthropic", "kind": "stream", "frame_count": 3, "schema_ok": True, "anomalies": []},
                "client_stream": {
                    "protocol": "openai",
                    "kind": "stream",
                    "frame_count": 4,
                    "schema_ok": False,
                    "anomalies": [{"code": "wire_outbound_missing_terminal", "detail": f"auto-closed {secret_canary}", "healed": True}],
                },
                "healed_frames": 1,
            },
            outcome_category="success",
            status_code=200,
            known_secrets=(secret_canary,),
        )
    evs_anom = col_anom.drain_with_cap_summary()
    assert len(evs_anom) == 1
    assert evs_anom[0]["event_code"] == "NH_WIRE_ANOMALY"
    assert evs_anom[0]["severity"] == "WARNING"
    assert res_anom["ok"] is False and res_anom["healed_frames"] == 1
    assert len(res_anom["anomalies"]) == 1 and res_anom["anomalies"][0]["healed"] is True
    assert secret_canary not in json.dumps(evs_anom)


def test_wire_preserves_last_http_503_when_router_returns_502():
    attempt = dict(attempt_kind='upstream_call', status_code=503, error_class='5xx',
                   error_wire_shape={'http_status': 503, 'error_code': 'API_KEY_AUTH_OVERLOADED'})
    trace = build_wire_trace_payload(outcome_category='final_error', status_code=502, error_class='5xx',
                                     attempts=[attempt, {'attempt_kind': 'gate_blocked'}], is_stream=True)
    assert trace['stages']['upstream_res']['status_code'] == 503
    assert trace['stages']['client_res']['status_code'] == 502
    assert trace['error_stage']['code'] == 'upstream_http_5xx'
    assert trace['error_stage']['label'] == 'Upstream HTTP 503'
    assert trace['ok']
    later = dict(attempt_kind='upstream_call', status_code=502, error_class='5xx')
    trace = build_wire_trace_payload(outcome_category='final_error', status_code=502, error_class='5xx',
                                     attempts=[attempt, later])
    assert trace['stages']['upstream_res']['status_code'] == 502


def test_error_status_does_not_false_positive_wire_anomaly() -> None:
    col = RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-wt-to", trace_id="trc-wt-to"), collector=col):
        trace_obj = record_wire_trace_event(
            src_proto="openai",
            dst_proto="gemini_v1beta",
            is_stream=False,
            stream_started=False,
            client_req_payload={"model": "router", "messages": [{"role": "user", "content": "hello"}]},
            client_res_payload={"error": {"message": "ReadTimeout after 300s"}},
            outcome_category="final_error",
            status_code=504,
            error_class="timeout",
        )
    evs = col.drain_with_cap_summary()
    assert evs[0]["event_code"] == "NH_WIRE_TRACE"
    assert evs[0]["severity"] == "INFO"
    assert trace_obj["ok"] is True
    assert trace_obj["error_stage"]["code"] == "upstream_timeout_pre_byte"
    assert trace_obj["stages"]["client_res"]["kind"] == "error_response"


def test_record_wire_trace_without_active_context_returns_redacted_payload() -> None:
    sec = "sk-outside-ctx-secret-555"
    out = build_wire_trace_payload(
        src_proto="openai",
        dst_proto="openai",
        error_wire_shape={"note": f"err {sec}"},
        outcome_category="final_error",
        status_code=502,
        error_class="5xx",
        known_secrets=(sec,),
    )
    assert out["error_stage"]["code"] == "upstream_http_5xx"
    assert sec not in json.dumps(out)
    out2 = record_wire_trace_event(
        src_proto="openai",
        dst_proto="openai",
        outcome_category="success",
        status_code=200,
    )
    assert out2["ok"] is True


def test_tap_mode_committed_stream_sets_stage4_stream_tap_passthrough_instead_of_error_response() -> None:
    payload = build_wire_trace_payload(
        src_proto="openai_responses",
        dst_proto="openai_responses",
        is_stream=True,
        stream_started=True,
        stream_wire_trace={
            "upstream_stream": {
                "protocol": "openai_responses",
                "kind": "stream",
                "frame_count": 3936,
                "schema_ok": True,
                "anomalies": [],
            },
            "client_stream": None,
            "healed_frames": 0,
        },
        outcome_category="final_error",
        status_code=502,
        error_class="stream_error",
    )
    st4 = payload["stages"]["client_res"]
    assert st4["kind"] == "stream_tap_passthrough"
    assert st4["stream_started"] is True
    assert st4["frame_count"] == 3936
    assert st4["status_code"] == 502
    assert payload["ok"] is True
    assert payload["error_stage"]["code"] == "upstream_mid_stream"
