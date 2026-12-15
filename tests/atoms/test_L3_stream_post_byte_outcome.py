"""Unit tests for L3_protocol_bridge/stream_post_byte_outcome."""
from __future__ import annotations

import httpx
import pytest

from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, RequestEventCollector, bind_log_context
from app.atoms.L2_domain.capability_and_gate import GateResult
from app.atoms.L2_domain.error_script_custom_rules import clear_all_failure_streaks
from app.atoms.L2_domain.stream_health_guard import clear_stream_health_state, get_mid_stream_cooldown_until
from app.atoms.L3_protocol_bridge.bridge_capability_resolver import resolve_leg_capabilities
from app.atoms.L3_protocol_bridge.stream_post_byte_outcome import finalize_post_byte_stream_outcome
from app.atoms.L3_protocol_bridge.upstream_exec_types import OpenUpstreamStream


@pytest.fixture(autouse=True)
def _reset_ram_state():
    clear_stream_health_state()
    clear_all_failure_streaks()
    yield
    clear_stream_health_state()
    clear_all_failure_streaks()


def _open_stream(*, cred: dict | None = None, leg: dict | None = None) -> OpenUpstreamStream:
    prov = {"id": "prov-xing", "protocol": "openai_responses", "billing_mode": "topup"}
    lg = leg or {"id": "XING-1", "provider_id": "prov-xing", "model_id": "gpt-6.1-sol", "error_script_preset": "standard"}
    rb = resolve_leg_capabilities(prov, lg)
    req = httpx.Request("POST", "https://api.example-relay.invalid/v1/responses")
    return OpenUpstreamStream(
        response=httpx.Response(200, headers={"content-type": "text/event-stream"}, content=b"", request=req),
        leg=lg, provider=prov, cred=cred or {"id": "c1", "key_generation": 1}, gate=GateResult(True),
        resolved_bridge=rb, effective_tx=None, issuer_id="XING-1:c1", attempts=(), known_secrets=("sk-live-secret",),
    )


def _fail(os_obj: OpenUpstreamStream, **kwargs) -> tuple[str, str, object, int]:
    base = {"session_id": "s1", "turn_id": "t1", "turn_source": "test", "db_path": None, "stream_ok": False}
    return finalize_post_byte_stream_outcome(os_obj, **{**base, **kwargs})


def test_sustained_success_stream_returns_200_and_clears_burst_history() -> None:
    os_obj = _open_stream()
    for ts in (100.0, 200.0, 300.0):
        assert _fail(os_obj, err_cls="stream_error", terminal_error={"code": "upstream_error"}, err_msg="drop", ts=ts)[3] == 502
    assert get_mid_stream_cooldown_until("XING-1", "c1", now=310.0) > 0.0
    action, err_code, err_ws, status = finalize_post_byte_stream_outcome(
        os_obj, session_id="s1", turn_id="t1", turn_source="test", db_path=None,
        stream_ok=True, duration_s=65.0, ts=410.0,
    )
    assert (action, err_code, err_ws, status) == ("", "", None, 200)
    assert get_mid_stream_cooldown_until("XING-1", "c1", now=410.0) == 0.0


def test_client_abort_returns_499_without_penalising_key() -> None:
    os_obj = _open_stream()
    assert _fail(os_obj, aborted=True)[3] == 499
    assert get_mid_stream_cooldown_until("XING-1", "c1") == 0.0


def test_router_deadline_always_stops_without_penalising_key() -> None:
    from app.atoms.L2_domain.error_script_custom_rules import record_cred_failure

    opened = _open_stream()
    for ts in (100, 101, 102):
        assert _fail(opened, err_cls="router_deadline", ts=ts) == ("stop", "router_deadline", None, 504)
    assert get_mid_stream_cooldown_until("XING-1", "c1", now=103) == 0
    assert record_cred_failure("c1", "XING-1") == 1


def test_known_route_loop_post_commit_stops_without_streak_or_burst() -> None:
    from app.atoms.L2_domain.error_script_custom_rules import record_cred_failure

    opened = _open_stream()
    terminal = {'code': 'request_loop_detected', 'message': 'relay routing failed'}
    for ts in (100, 101, 102):
        action, code, shape, status = _fail(opened, terminal_error=terminal, err_msg=terminal['message'], ts=ts)
        assert (action, code, status) == ('stop', 'request_loop_detected', 502)
        assert shape['dst_proto'] == 'openai_responses'
    assert get_mid_stream_cooldown_until('XING-1', 'c1', now=103) == 0
    assert record_cred_failure('c1', 'XING-1') == 1


def test_midstream_terminal_error_returns_script_action_and_wire_shape() -> None:
    os_obj = _open_stream()
    action, err_code, err_ws, status = _fail(
        os_obj, err_cls="stream_error",
        terminal_error={"code": "upstream_error", "message": "Unable to forward upstream stream sk-live-secret"},
        err_msg="Unable to forward upstream stream sk-live-secret",
    )
    assert (action, err_code, status) == ("stop", "upstream_error", 502)
    assert isinstance(err_ws, dict) and err_ws.get("body_kind") and err_ws.get("dst_proto") == "openai_responses"
    assert "sk-live-secret" not in str(err_ws)


def test_timeout_and_sse_status_precedence_map_final_status() -> None:
    os_obj = _open_stream()
    assert _fail(os_obj, err_cls="timeout", terminal_error={"code": "timeout"}, err_msg="timeout")[3] == 504
    assert _fail(os_obj, terminal_error={"code": "rate_limit", "status": 429}, err_msg="slow down")[3] == 429


def test_midstream_failures_emit_custom_rule_and_burst_cooldown_events() -> None:
    os_obj = _open_stream()
    col = RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-pbo-1", trace_id="trc-pbo-1"), collector=col):
        for ts in (700.0, 701.0, 702.0):
            _fail(os_obj, terminal_error={"code": "upstream_error", "message": "Unable to forward upstream stream"}, err_msg="boom", ts=ts)
    evs = col.drain_with_cap_summary()
    burst = [e for e in evs if e["event_code"] == "NH_STREAM_BURST_COOLDOWN"]
    assert burst and burst[0]["severity"] == "WARNING"
    assert burst[0]["source"] == "stream_post_byte_outcome"
    assert burst[0]["context"]["burst_count"] >= 3
    assert all(e.get("request_id") == "req-pbo-1" for e in evs)


def test_custom_rule_match_is_reported_with_post_byte_flag() -> None:
    leg = {
        "id": "XING-1", "provider_id": "prov-xing", "model_id": "gpt-6.1-sol", "error_script_preset": "custom",
        "error_script": {
            "5xx": [{"action": "next_leg"}], "429": [{"action": "next_leg"}], "4xx": [{"action": "stop"}],
            "timeout": [{"action": "next_leg"}], "stream_error": [{"action": "stop"}],
            "key_exhausted": [{"action": "next_leg"}], "turn_limit": [{"action": "next_leg"}],
            "custom_rules": [{
                "id": "cr-pbo", "name": "Forward Stream Cooldown", "status_codes": [502],
                "body_pattern": "Unable to forward upstream stream", "steps": [{"action": "stop"}],
            }],
        },
    }
    os_obj = _open_stream(leg=leg)
    col = RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-pbo-2", trace_id="trc-pbo-2"), collector=col):
        _fail(os_obj, terminal_error={"code": "upstream_error", "message": "Unable to forward upstream stream"},
              err_msg="Unable to forward upstream stream")
    matched = [e for e in col.drain_with_cap_summary() if e["event_code"] == "NH_ES_CUSTOM_RULE_MATCHED"]
    assert matched and matched[0]["context"] == {"rule_id": "cr-pbo", "rule_name": "Forward Stream Cooldown", "post_byte": True}
