"""Unit tests for L3_protocol_bridge/log_event_codec."""
from __future__ import annotations

import json

from app.atoms.L3_protocol_bridge.log_event_codec import (
    cap_json_bytes,
    classify_bridge_code,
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
    assert classify_bridge_code("NH_TURN_LIMIT_REACTIVE") == ("WARNING", "routing_gate")
    assert classify_bridge_code("NH_TURN_LIMIT_BLOCKED") == ("WARNING", "routing_gate")
    assert classify_bridge_code("NH_TURN_LIMIT_CRED_SKIPPED") == ("INFO", "routing_gate")


def test_redact_nested_secrets_circular_cap_bytes_and_attempt_db_serializer() -> None:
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

    att = serialize_attempt_for_db(
        {
            "attempt_no": 1, "attempt_uid": "req-1:a1", "leg_id": "L1", "dst_proto": "anthropic",
            "status_code": 400, "error_code": "bad_request", "cap_reached": True, "matched_window_id": "w1",
            "error_wire_shape": {"error": {"message": "bad sk-live-secret-99999"}},
            "warnings": [{"code": "effort_clamped"}],
        }
    )
    assert att["attempt_uid"] == "req-1:a1" and att["cap_reached"] is True and att["matched_window_id"] == "w1"
    assert "sk-live-secret-99999" not in att["error_wire_shape_json"]
    assert att["warnings_count"] == 1
