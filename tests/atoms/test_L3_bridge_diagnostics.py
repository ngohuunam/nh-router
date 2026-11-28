"""Unit tests for L3_protocol_bridge/bridge_diagnostics."""
from __future__ import annotations

import io
import json
import logging

import httpx
import pytest
from protocol_bridge import (
    LOGGER_NAME,
    DiagnosticWarning,
    InMemoryLRUSidecar,
    translate_response,
)

from app.atoms.L3_protocol_bridge.bridge_diagnostics import (
    BridgeJsonFormatter,
    BridgeManagedLogHandler,
    build_non_sse_stream_warning,
    configure_bridge_observability,
    drain_sidecar_warnings,
    emit_bridge_warnings,
    has_explicit_non_sse_content_type,
    is_sse_content_type,
    poll_sidecar_diagnostics,
    redact_nested_secrets,
    serialize_warning,
    serialize_warnings,
    summarize_unexpected_payload,
    summarize_upstream_error,
    teardown_bridge_observability,
)


def test_configure_observability_idempotent_teardown_and_live_sdk_logging(monkeypatch: pytest.MonkeyPatch) -> None:
    pb_log = logging.getLogger(LOGGER_NAME)
    orig_level = pb_log.level
    orig_prop = pb_log.propagate
    teardown_bridge_observability()
    try:
        assert any(isinstance(h, logging.NullHandler) for h in pb_log.handlers)
        stream = io.StringIO()
        h_custom = BridgeManagedLogHandler(stream)
        h1 = configure_bridge_observability(level="WARNING", handler=h_custom)
        assert h1 is h_custom
        assert pb_log.propagate is False
        assert pb_log.level == logging.WARNING

        # Calling configure_bridge_observability again must NOT duplicate managed handlers
        h2 = configure_bridge_observability(debug=True)
        managed = [h for h in pb_log.handlers if isinstance(h, BridgeManagedLogHandler)]
        assert len(managed) == 1
        assert h2 is h1
        assert pb_log.level == logging.DEBUG
        assert any(isinstance(h, logging.NullHandler) for h in pb_log.handlers)

        # Trigger live SDK drift log and ensure JSON formatting & zero secret leakage
        canary_text = "CANARY-PROMPT-DO-NOT-LEAK"
        canary_sig = "sig_canary_secret_9876543210"
        drifted_resp = {
            "responseId": "resp_g_drift",
            "candidates": [
                {
                    "finishReason": "CUSTOM_GW_STOP",
                    "content": {
                        "role": "model",
                        "parts": [
                            {"text": canary_text, "thought_signature": canary_sig},
                        ],
                    },
                }
            ],
        }
        warns: list[DiagnosticWarning] = []
        translate_response(drifted_resp, "gemini_v1beta", "openai", model_id="gemini-3-pro", warnings=warns)
        assert len(warns) >= 2

        lines = [json.loads(ln) for ln in stream.getvalue().splitlines() if ln.strip()]
        assert len(lines) >= 2
        codes = {rec["code"] for rec in lines}
        assert "response_unknown_part_shape" in codes
        assert "response_unmapped_finish_reason" in codes
        assert all(isinstance(rec.get("wire_shape"), dict) or rec.get("wire_shape") is not None for rec in lines)
        raw_dump = stream.getvalue()
        assert canary_text not in raw_dump
        assert canary_sig not in raw_dump
    finally:
        teardown_bridge_observability()
        assert not any(isinstance(h, BridgeManagedLogHandler) for h in pb_log.handlers)
        assert any(isinstance(h, logging.NullHandler) for h in pb_log.handlers)
        assert pb_log.level == orig_level
        assert pb_log.propagate == orig_prop

    # Env var NH_BRIDGE_LOG_LEVEL=DEBUG should configure DEBUG when explicit args omitted
    monkeypatch.setenv("NH_BRIDGE_LOG_LEVEL", "DEBUG")
    try:
        configure_bridge_observability()
        assert pb_log.level == logging.DEBUG
    finally:
        teardown_bridge_observability()


def test_warning_serialization_emit_and_sidecar_drain(caplog: pytest.LogCaptureFixture) -> None:
    w = DiagnosticWarning(
        code="sse_unknown_delta_keys",
        message="Unknown keys ['thought_signature']",
        field="candidates[0].content.parts[0]",
        spec_ref="VENDOR-PROTOCOL-RULES#S08",
        wire_shape={"protocol": "gemini_v1beta", "unknown_keys": ["thought_signature"]},
    )
    d = serialize_warning(w)
    assert d["code"] == "sse_unknown_delta_keys"
    assert d["field"] == "candidates[0].content.parts[0]"
    assert d["spec_ref"] == "VENDOR-PROTOCOL-RULES#S08"
    assert d["wire_shape"] == {"protocol": "gemini_v1beta", "unknown_keys": ["thought_signature"]}
    assert serialize_warnings([w]) == [d]

    logger = logging.getLogger("test.bridge_diagnostics.emit")
    with caplog.at_level(logging.WARNING, logger="test.bridge_diagnostics.emit"):
        emitted = emit_bridge_warnings(
            logger,
            [w],
            request_id="req-diag-1",
            leg_id="leg-g",
            up_proto="gemini_v1beta",
            model_id="gemini-3-pro",
            stage="stream",
        )
    assert emitted == [d]
    assert len(caplog.records) == 1
    assert getattr(caplog.records[0], "pb_drift", None) == d

    # Sidecar LRU eviction warning + drain_warnings
    now_box = [100.0]
    sidecar = InMemoryLRUSidecar(max_entries=1, max_total_bytes=1024, default_ttl_s=5.0, clock=lambda: now_box[0])
    sidecar.set_bytes("pb:sc:k1", b'{"a":1}')
    sidecar.set_bytes("pb:sc:k2", b'{"b":2}')
    now_box[0] = 200.0
    assert sidecar.get_bytes("pb:sc:k2") is None

    assert drain_sidecar_warnings(None) == ()
    with caplog.at_level(logging.WARNING, logger="test.bridge_diagnostics.emit"):
        polled = poll_sidecar_diagnostics(logger, sidecar)
    polled_codes = {item["code"] for item in polled}
    assert "sidecar_lru_evicted" in polled_codes
    assert "sidecar_ttl_expired" in polled_codes
    assert drain_sidecar_warnings(sidecar) == ()


def test_error_wire_shape_redaction_and_content_type_guards() -> None:
    sec = "opaque-canary-token-xyz-777"
    plain_err = summarize_upstream_error(502, f"<html>Bad Gateway token={sec}</html>", dst_proto="openai", known_secrets=(sec,))
    assert plain_err["body_kind"] == "text"
    assert plain_err["http_status"] == 502
    assert sec not in json.dumps(plain_err)

    gem_err = summarize_upstream_error(
        400,
        json.dumps([{"error": {"code": 400, "message": f"bad secret {sec}", "status": "INVALID_ARGUMENT", "param": sec}}]),
        dst_proto="gemini_v1beta",
        known_secrets=(sec,),
    )
    assert gem_err["body_kind"] == "json_array"
    assert gem_err["error_status"] == "INVALID_ARGUMENT"
    assert sec not in json.dumps(gem_err)

    unexp = summarize_unexpected_payload({"choices": [{"text": f"hello {sec}"}]}, known_secrets=(sec,))
    assert unexp == {"choices": [{"text": "str(len=33)"}]}
    assert redact_nested_secrets([f"Bearer {sec}"], (sec,)) == ["Bearer [REDACTED]"]

    assert is_sse_content_type({"Content-Type": "text/event-stream; charset=utf-8"}) is True
    assert is_sse_content_type({"content-type": "application/json"}) is False
    assert has_explicit_non_sse_content_type({}) is False
    assert has_explicit_non_sse_content_type({"Content-Type": "text/event-stream; charset=utf-8"}) is False
    assert has_explicit_non_sse_content_type({"Content-Type": "application/json"}) is True
    assert has_explicit_non_sse_content_type(httpx.Headers({"content-type": "text/html"})) is True

    warn, err_ws = build_non_sse_stream_warning(
        200,
        "application/json; charset=utf-8",
        json.dumps([{"error": {"code": 400, "message": f"hidden {sec}"}}]).encode("utf-8"),
        dst_proto="gemini_v1beta",
        known_secrets=(sec,),
    )
    assert warn.code == "sse_non_sse_content_type"
    assert err_ws["body_kind"] == "json_array"
    assert err_ws["content_type"] == "application/json"
    assert sec not in json.dumps(warn.to_dict())
    assert isinstance(BridgeJsonFormatter(), logging.Formatter)


def test_rem13_emit_attempt_bridge_warnings_preserves_per_attempt_context_and_no_dedupe_collision() -> None:
    from app.atoms.L0_foundation.log_correlation import (
        LogCorrelationContext,
        RequestEventCollector,
        bind_log_context,
    )
    from app.atoms.L3_protocol_bridge.bridge_diagnostics import emit_attempt_bridge_warnings
    from app.atoms.L3_protocol_bridge.upstream_exec_types import AttemptTrace

    w = DiagnosticWarning(
        code="effort_clamped",
        message="Clamped reasoning effort to high",
        field="output_config.effort",
        spec_ref="VENDOR-PROTOCOL-RULES#S04",
    )
    a1 = AttemptTrace(
        attempt_no=1, leg_id="L1", provider_id="P1", model_id="claude-sonnet-4",
        dst_proto="anthropic", status_code=502, attempt_uid="req-r13:a1",
        warnings=(serialize_warning(w),),
    )
    a2 = AttemptTrace(
        attempt_no=2, leg_id="L2", provider_id="P2", model_id="claude-sonnet-4",
        dst_proto="anthropic", status_code=200, attempt_uid="req-r13:a2",
        warnings=(serialize_warning(w),),
    )
    col = RequestEventCollector()
    logger = logging.getLogger("test.bridge_diagnostics.rem13")
    with bind_log_context(LogCorrelationContext(request_id="req-r13", trace_id="trc-r13"), collector=col):
        emitted = emit_attempt_bridge_warnings(
            logger, (a1, a2), request_id="req-r13", default_stage="response",
        )
    assert len(emitted) == 2
    evs = col.snapshot()
    assert len(evs) == 2
    assert evs[0]["attempt_no"] == 1 and evs[0]["leg_id"] == "L1" and evs[0]["provider_id"] == "P1"
    assert evs[1]["attempt_no"] == 2 and evs[1]["leg_id"] == "L2" and evs[1]["provider_id"] == "P2"


def test_cross_dedupe_capture_handler_and_emit_bridge_warnings_preserves_distinct_event_types() -> None:
    from app.atoms.L0_foundation.log_correlation import (
        LogCorrelationContext,
        RequestEventCollector,
        bind_log_context,
    )
    from app.atoms.L3_protocol_bridge.log_event_pipeline import BridgeRecordCaptureHandler

    pb_log = logging.getLogger(LOGGER_NAME)
    cap_h = BridgeRecordCaptureHandler()
    pb_log.addHandler(cap_h)
    orig_lvl = pb_log.level
    pb_log.setLevel(logging.DEBUG)
    col = RequestEventCollector()
    router_log = logging.getLogger("test.bridge_diagnostics.cross_dedupe")
    try:
        w_a = DiagnosticWarning(
            code="sse_unknown_event_type",
            message="Unknown OpenAI Responses SSE event type 'custom.event_a'.",
            field="type",
            spec_ref="docs/vendor-official/openai/responses-streaming-events.md",
            wire_shape={"protocol": "openai_responses", "event_type": "custom.event_a"},
        )
        w_b = DiagnosticWarning(
            code="sse_unknown_event_type",
            message="Unknown OpenAI Responses SSE event type 'custom.event_b'.",
            field="type",
            spec_ref="docs/vendor-official/openai/responses-streaming-events.md",
            wire_shape={"protocol": "openai_responses", "event_type": "custom.event_b"},
        )
        with bind_log_context(
            LogCorrelationContext(request_id="req-xdedupe", trace_id="trc-xdedupe", attempt_no=1),
            collector=col,
        ):
            # 1) Live capture via stdlib logger (formatted message differs from bare DiagnosticWarning.message)
            for w in (w_a, w_b, w_a):
                pb_log.warning(
                    "protocol_bridge diagnostic code=%s field=%s msg=%s wire_shape=%s",
                    w.code, w.field, w.message, w.wire_shape,
                    extra={"pb_code": w.code, "pb_field": w.field, "pb_spec_ref": w.spec_ref, "pb_wire_shape": w.wire_shape},
                )
            # 2) Post-stream re-emission via emit_bridge_warnings (bare w.message)
            emit_bridge_warnings(
                router_log, [w_a, w_b],
                request_id="req-xdedupe", leg_id="XING-1", up_proto="openai_responses",
                model_id="gpt-6.1-sol", stage="stream", attempt_no=1,
            )
        evs = col.snapshot()
        assert len(evs) == 2
        ev_types = [e["wire_shape"]["event_type"] for e in evs]
        assert ev_types == ["custom.event_a", "custom.event_b"]
    finally:
        pb_log.removeHandler(cap_h)
        pb_log.setLevel(orig_lvl)
