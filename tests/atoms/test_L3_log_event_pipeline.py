"""Unit tests for L3_protocol_bridge/log_event_pipeline."""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from protocol_bridge import LOGGER_NAME

from app.atoms.L0_foundation.log_correlation import (
    LogCorrelationContext,
    RequestEventCollector,
    bind_log_context,
    get_event_collector,
)
from app.atoms.L1_persistence.repo_logs_diagnostics import query_diagnostic_events, query_system_events
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_log_writer import AsyncSqliteLogWriter, register_loop_writer
from app.atoms.L1_persistence.sqlite_tx import read_connection
from app.atoms.L3_protocol_bridge.log_event_pipeline import (
    BridgeJsonFormatter,
    BridgeRecordCaptureHandler,
    attach_runtime_file_handlers,
    audit_control_mutation,
    cap_json_bytes,
    classify_bridge_code,
    detach_runtime_file_handlers,
    emit_system_event,
    record_http_rejection,
    redact_nested_secrets,
    serialize_attempt_for_db,
)


def test_classify_bridge_code_all_categories() -> None:
    assert classify_bridge_code("effort_clamped", has_wire_shape=False) == ("DEBUG", "request_coercion")
    assert classify_bridge_code("effort_clamped", has_wire_shape=True, stage="stream") == ("WARNING", "stream_drift")
    assert classify_bridge_code("sidecar_lru_evicted") == ("INFO", "sidecar_lifecycle")
    assert classify_bridge_code("sidecar_issuer_mismatch") == ("WARNING", "sidecar_security")
    assert classify_bridge_code("NH_RC11_RECOVERY_APPLIED") == ("INFO", "recovery")
    assert classify_bridge_code("recovery_unmatched_400") == ("WARNING", "recovery")
    assert classify_bridge_code("sse_unknown_delta_keys") == ("WARNING", "stream_drift")
    assert classify_bridge_code("response_missing_container") == ("WARNING", "response_drift")
    assert classify_bridge_code("invalid_protocol_payload") == ("WARNING", "bridge_validation")
    assert classify_bridge_code("NH_HTTP_AUTH_REJECTED") == ("WARNING", "http_security")
    assert classify_bridge_code("NH_SYS_STARTUP") == ("INFO", "lifecycle")
    assert classify_bridge_code("NH_CTRL_MUTATION") == ("INFO", "control_audit")
    assert classify_bridge_code("NH_GATE_BLOCKED_ALL") == ("WARNING", "routing_gate")


def test_redact_nested_secrets_circular_and_cap_json_bytes() -> None:
    sec = "tok-canary-opaque-999"
    cyclic: dict[str, object] = {}
    cyclic["self"] = cyclic
    cyclic[sec] = "value"
    cyclic["authorization"] = "raw-bearer-value"
    red = redact_nested_secrets(cyclic, (sec,))
    assert red["[REDACTED_KEY]"] == "value"
    assert red["authorization"] == "[REDACTED]"
    assert red["self"] == "[CIRCULAR]"

    big = {"big": "x" * 6000}
    capped = cap_json_bytes(big, max_bytes=4096)
    assert len(capped.encode("utf-8")) <= 4096
    parsed = json.loads(capped)
    assert parsed["_truncated"] is True and parsed["original_bytes"] > 6000


def test_bridge_capture_handler_filters_pb_drift_and_sidecar_lifecycle() -> None:
    pb_log = logging.getLogger(LOGGER_NAME)
    cap_h = BridgeRecordCaptureHandler()
    pb_log.addHandler(cap_h)
    orig_lvl = pb_log.level
    pb_log.setLevel(logging.DEBUG)
    try:
        with bind_log_context(
            LogCorrelationContext(request_id="req-cap-1", trace_id="trc-cap-1", attempt_no=1),
            collector=RequestEventCollector(),
            active_secrets=("sec-val-123",),
        ):
            # Emitting with pb_drift must be skipped to prevent duplication
            pb_log.warning("drift", extra={"pb_drift": {"code": "sse_malformed_json"}})
            # Sidecar normal TTL/LRU lifecycle must be excluded from per-request collector
            pb_log.info("evicted", extra={"pb_code": "sidecar_lru_evicted"})
            # Live SDK warning without pb_drift is captured & deduped by (code, field, attempt_no)
            pb_log.warning(
                "Bad key sec-val-123",
                extra={"pb_code": "sse_unknown_delta_keys", "pb_field": "choices[0]", "pb_wire_shape": {"k": 1}},
            )
            pb_log.warning(
                "Duplicate",
                extra={"pb_code": "sse_unknown_delta_keys", "pb_field": "choices[0]", "pb_wire_shape": {"k": 1}},
            )
            col = get_event_collector()
            assert col is not None
            evs = col.snapshot()
            assert len(evs) == 1
            assert evs[0]["event_code"] == "sse_unknown_delta_keys"
            assert "sec-val-123" not in evs[0]["message_redacted"]
    finally:
        pb_log.removeHandler(cap_h)
        pb_log.setLevel(orig_lvl)


def test_serialize_attempt_file_handlers_and_audit_helpers(tmp_path: Path) -> None:
    db = tmp_path / "pipe.db"
    init_database(db)
    att = serialize_attempt_for_db(
        {
            "attempt_no": 1, "attempt_uid": "req-1:a1", "leg_id": "L1", "dst_proto": "anthropic",
            "status_code": 400, "error_code": "bad_request", "cap_reached": True, "matched_window_id": "w1",
            "error_wire_shape": {"error": {"message": "bad sk-live-secret-99999"}}, "warnings": [{"code": "effort_clamped"}],
        }
    )
    assert att["attempt_uid"] == "req-1:a1" and att["cap_reached"] is True and att["matched_window_id"] == "w1"
    assert "sk-live-secret-99999" not in att["error_wire_shape_json"]
    assert att["warnings_count"] == 1

    # Sync fallback helpers + file handlers
    main_p, err_p = attach_runtime_file_handlers(tmp_path, level="INFO")
    try:
        logging.getLogger("app.test").warning("warn secret sk-file-secret-888")
    finally:
        detach_runtime_file_handlers()
    assert main_p.is_file() and err_p.is_file()
    assert "sk-file-secret-888" not in err_p.read_text(encoding="utf-8")
    assert isinstance(BridgeJsonFormatter(), logging.Formatter)

    assert emit_system_event(db, event_code="NH_SYS_STARTUP", component="main", message="started") is True
    assert record_http_rejection(db_path=db, status_code=401, event_code="NH_HTTP_AUTH_REJECTED", source="http_proxy", request_id="r1") is True
    assert audit_control_mutation(db_path=db, actor="admin", action="update", target_type="client", target_id="cli-1") is True

    async def _async_check() -> None:
        writer = AsyncSqliteLogWriter(db, batch_size=10, flush_interval_ms=20)
        await writer.start()
        register_loop_writer(asyncio.get_running_loop(), writer)
        try:
            assert audit_control_mutation(db_path=db, actor="admin", action="delete", target_type="leg", target_id="L9") is True
        finally:
            register_loop_writer(asyncio.get_running_loop(), None)
            await writer.flush_and_close()

    asyncio.run(_async_check())
    with read_connection(db) as conn:
        assert query_diagnostic_events(conn, event_code="NH_HTTP_AUTH_REJECTED")["total"] == 1
        assert query_system_events(conn, event_code="NH_CTRL_MUTATION")["total"] == 2


def test_rem11_attach_handlers_sets_and_restores_app_logger_level_with_root_warning(tmp_path: Path) -> None:
    root_lgr = logging.getLogger()
    app_lgr = logging.getLogger("app")
    child_lgr = logging.getLogger("app.rem11_child_probe")
    orig_root = root_lgr.level
    orig_app = app_lgr.level
    orig_prop = app_lgr.propagate
    detach_runtime_file_handlers()
    root_lgr.setLevel(logging.WARNING)
    app_lgr.setLevel(logging.NOTSET)
    try:
        main_p, _err_p = attach_runtime_file_handlers(tmp_path, level="DEBUG")
        assert app_lgr.level == logging.DEBUG
        assert app_lgr.propagate is True
        child_lgr.debug("rem11 debug payload check")
        detach_runtime_file_handlers()
        assert app_lgr.level == logging.NOTSET
        records = [json.loads(ln) for ln in main_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        assert any(r.get("logger") == "app.rem11_child_probe" and r.get("level") == "DEBUG" for r in records)
    finally:
        detach_runtime_file_handlers()
        root_lgr.setLevel(orig_root)
        app_lgr.setLevel(orig_app)
        app_lgr.propagate = orig_prop


def test_bridge_capture_handler_preserves_distinct_unknown_sse_event_types() -> None:
    pb_log = logging.getLogger(LOGGER_NAME)
    cap_h = BridgeRecordCaptureHandler()
    pb_log.addHandler(cap_h)
    orig_lvl = pb_log.level
    pb_log.setLevel(logging.DEBUG)
    try:
        with bind_log_context(
            LogCorrelationContext(request_id="req-cap-2", trace_id="trc-cap-2", attempt_no=1),
            collector=RequestEventCollector(),
        ):
            pb_log.warning(
                "Unknown 'custom.event_a'",
                extra={
                    "pb_code": "sse_unknown_event_type",
                    "pb_field": "type",
                    "pb_wire_shape": {"protocol": "openai_responses", "event_type": "custom.event_a"},
                },
            )
            pb_log.warning(
                "Unknown 'custom.event_b'",
                extra={
                    "pb_code": "sse_unknown_event_type",
                    "pb_field": "type",
                    "pb_wire_shape": {"protocol": "openai_responses", "event_type": "custom.event_b"},
                },
            )
            pb_log.warning(
                "Unknown 'custom.event_a' repeat",
                extra={
                    "pb_code": "sse_unknown_event_type",
                    "pb_field": "type",
                    "pb_wire_shape": {"protocol": "openai_responses", "event_type": "custom.event_a"},
                },
            )
            col = get_event_collector()
            assert col is not None
            evs = col.snapshot()
            assert len(evs) == 2
            assert [e["wire_shape"]["event_type"] for e in evs] == ["custom.event_a", "custom.event_b"]
    finally:
        pb_log.removeHandler(cap_h)
        pb_log.setLevel(orig_lvl)
