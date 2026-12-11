"""[ATOM] L3_protocol_bridge/log_event_codec — PB code taxonomy, nested key/value redaction, JSON byte capping, and AttemptTrace serializer
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: warning codes, nested dicts/strings, AttemptTrace -> Outputs: classifications, redacted payloads, DB dicts
"""
from __future__ import annotations

import copy
import json
import re
from collections.abc import Iterable, Mapping
from contextlib import suppress
from typing import Any

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.log_correlation import MAX_ERROR_MSG_CHARS, MAX_WIRE_SHAPE_BYTES, get_active_secrets

REQUEST_COERCION_CODES = frozenset({
    "effort_clamped", "tool_choice_downgraded", "sampling_params_dropped", "sampling_top_p_dropped",
    "thinking_disabled_unsupported", "mid_conversation_system_dropped", "assistant_prefill_stripped",
    "user_citations_stripped_2026_10_21", "assistant_document_stripped_2026_10_21",
    "dummy_thought_signature_injected", "responses_stream_options_filtered",
    "unbroken_run_trimmed_prefix", "native_tool_stripped",
})
SIDECAR_LIFECYCLE_CODES = frozenset({"sidecar_lru_evicted", "sidecar_ttl_expired"})
SIDECAR_SECURITY_CODES = frozenset({
    "corrupt_sidecar_payload", "invalid_sidecar_bytes", "invalid_sidecar_record",
    "sidecar_entry_too_large", "sidecar_issuer_mismatch", "sidecar_zip_bomb_rejected",
})
_RECOVERY_INFO_CODES = frozenset({"NH_RC11_RECOVERY_APPLIED"})
_RECOVERY_WARN_CODES = frozenset({"recovery_unmatched_400", "NH_RC11_RECOVERY_UNMATCHED"})
_CAPABILITY_CODES = frozenset({
    "native_tool_rejected", "chat_tools_with_reasoning_unsupported",
    "unknown_capability_key", "invalid_capability_layer",
})
_SENSITIVE_KEY_WORDS = frozenset({
    "authorization", "x_api_key", "x_goog_api_key", "x_admin_token", "x_agent_token", "x_daemon_token",
    "api_key", "apikey", "secret", "token", "access_token", "refresh_token", "private_key", "credential",
    "password", "cookie", "set_cookie",
})
_TOKEN_COUNT_KEYS = frozenset({
    "input_tokens", "output_tokens", "cached_tokens", "cache_read_tokens", "cache_write_tokens",
    "cache_creation_tokens", "total_tokens", "prompt_tokens", "completion_tokens", "reasoning_tokens",
    "max_tokens", "max_completion_tokens", "max_output_tokens", "estimated_tokens",
    "routing_estimated_context_tokens", "routing_image_tokens_each",
    "image_tokens_reference_low", "image_tokens_reference_high", "image_tokens_reference_unknown",
})
_SSE_ERR_STATUS_MAP = {
    "rate_limit_exceeded": 429, "resource_exhausted": 429, "too_many_requests": 429,
    "invalid_request_error": 400, "invalid_argument": 400, "permission_denied": 403, "authentication_error": 401,
}


def extract_sse_error_status(terminal_error: Mapping[str, Any] | None) -> int:
    if not isinstance(terminal_error, Mapping):
        return 502
    for key in ("status_code", "status", "http_status", "code"):
        val = terminal_error.get(key)
        if isinstance(val, int) and not isinstance(val, bool) and 400 <= val <= 599:
            return val
        if isinstance(val, str):
            s = val.strip().lower()
            if s.isdigit() and 400 <= int(s) <= 599:
                return int(s)
            if s in _SSE_ERR_STATUS_MAP:
                return _SSE_ERR_STATUS_MAP[s]
    et = str(terminal_error.get("type") or "").strip().lower()
    return _SSE_ERR_STATUS_MAP.get(et, 502)


def bridge_warning_dedupe_key(
    code: str, field: str, wire_shape: Any, attempt_no: int | None,
) -> tuple[str, str, str, int | None]:
    disc = ""
    if isinstance(wire_shape, Mapping):
        for k in ("event_type", "event", "content_type", "anomaly", "unknown_keys"):
            if (v := wire_shape.get(k)) not in (None, "", []):
                disc = f"{k}:{','.join(map(str, v)) if isinstance(v, (list, tuple)) else v}"
                break
    return (str(code or ""), str(field or ""), disc, attempt_no)


def classify_bridge_code(code: str, *, has_wire_shape: bool = False, stage: str = "response") -> tuple[str, str]:
    c = str(code or "").strip()
    if c in SIDECAR_LIFECYCLE_CODES:
        return "INFO", "sidecar_lifecycle"
    if c in SIDECAR_SECURITY_CODES:
        return "WARNING", "sidecar_security"
    if c in _RECOVERY_INFO_CODES:
        return "INFO", "recovery"
    if c in _RECOVERY_WARN_CODES:
        return "WARNING", "recovery"
    if c in REQUEST_COERCION_CODES:
        if not has_wire_shape:
            return "DEBUG", "request_coercion"
        return "WARNING", "stream_drift" if stage == "stream" else "response_drift"
    if c in _CAPABILITY_CODES:
        return ("WARNING" if c == "native_tool_rejected" or has_wire_shape else "INFO"), "capability"
    if c.startswith("sse_"):
        return "WARNING", "stream_drift"
    if c.startswith(("response_", "missing_")):
        return "WARNING", "response_drift"
    if c.startswith(("invalid_", "stateless_", "unsupported_")):
        return "WARNING", "bridge_validation"
    if c.startswith("NH_HTTP_"):
        return "WARNING", "http_security"
    if c == "NH_WIRE_TRACE":
        return "INFO", "wire_trace"
    if c == "NH_WIRE_ANOMALY" or c.startswith("wire_outbound_"):
        return "WARNING", "wire_trace"
    if c.startswith("NH_SYS_"):
        return "INFO", "lifecycle"
    if c.startswith("NH_CTRL_"):
        return "INFO", "control_audit"
    if c.startswith("NH_GATE_"):
        return ("WARNING" if c == "NH_GATE_BLOCKED_ALL" else "DEBUG"), "routing_gate"
    if c.startswith("NH_TURN_LIMIT_"):
        return ("INFO" if c == "NH_TURN_LIMIT_CRED_SKIPPED" else "WARNING"), "routing_gate"
    return "WARNING", ("stream_drift" if stage == "stream" else ("response_drift" if has_wire_shape else "bridge"))


def _is_sensitive_key(key: str) -> bool:
    low = key.strip().lower().replace("-", "_")
    sensitive_words = ("secret", "password", "private_key", "api_key", "apikey", "cookie", "authorization", "credential", "bearer")
    if low in _SENSITIVE_KEY_WORDS or any(w in low for w in sensitive_words):
        return True
    return "token" in low and low not in _TOKEN_COUNT_KEYS


def clean_secret_list(known_secrets: Iterable[str]) -> tuple[str, ...]:
    merged = [str(s) for s in known_secrets if s and isinstance(s, str)]
    for s in get_active_secrets():
        if s and s not in merged:
            merged.append(s)
    return tuple(merged)


def redact_nested_secrets(val: Any, known_secrets: Iterable[str] = (), *, _seen: set[int] | None = None) -> Any:
    secrets = clean_secret_list(known_secrets)
    if val is None or isinstance(val, (bool, int, float)):
        return val
    if isinstance(val, bytes):
        val = val.decode("utf-8", errors="replace")
    if isinstance(val, str):
        return redact_secrets(val, known_secrets=secrets)
    seen = set() if _seen is None else _seen
    if id(val) in seen:
        return "[CIRCULAR]"
    seen.add(id(val))
    try:
        if isinstance(val, Mapping):
            out: dict[str, Any] = {}
            for k, v in val.items():
                ks = str(k)
                ks_redacted = redact_secrets(ks, known_secrets=secrets)
                key_out = "[REDACTED_KEY]" if ks_redacted != ks else ks
                out[key_out] = "[REDACTED]" if _is_sensitive_key(ks) and v is not None else (
                    redact_nested_secrets(v, secrets, _seen=seen)
                )
            return out
        if isinstance(val, (list, tuple)):
            return [redact_nested_secrets(item, secrets, _seen=seen) for item in val]
        return redact_secrets(str(val), known_secrets=secrets)
    finally:
        seen.discard(id(val))


def cap_json_bytes(obj: Any, *, max_bytes: int = MAX_WIRE_SHAPE_BYTES, known_secrets: Iterable[str] = ()) -> str:
    if obj is None or obj == "":
        return ""
    clean = obj
    if isinstance(obj, str):
        with suppress(json.JSONDecodeError, ValueError):
            clean = json.loads(obj)
    redacted = redact_nested_secrets(clean, known_secrets)
    encoded = json.dumps(redacted, ensure_ascii=False, sort_keys=True, default=str)
    raw_b = encoded.encode("utf-8")
    if len(raw_b) <= max_bytes:
        return encoded
    snippet = raw_b[: max(32, max_bytes - 64)].decode("utf-8", errors="ignore")
    out = json.dumps({"_truncated": True, "original_bytes": len(raw_b), "preview": snippet}, ensure_ascii=False)
    while len(out.encode("utf-8")) > max_bytes and snippet:
        snippet = snippet[: max(0, len(snippet) - max(1, (len(out.encode("utf-8")) - max_bytes) // 2))]
        out = json.dumps({"_truncated": True, "original_bytes": len(raw_b), "preview": snippet}, ensure_ascii=False)
    return out


def serialize_warning_dict(warning: Any, *, known_secrets: Iterable[str] = ()) -> dict[str, Any]:
    if isinstance(warning, Mapping):
        raw = dict(warning)
    elif hasattr(warning, "to_dict"):
        raw = dict(warning.to_dict())
    else:
        raw = {
            "code": getattr(warning, "code", ""), "message": getattr(warning, "message", ""),
            "field": getattr(warning, "field", ""), "spec_ref": getattr(warning, "spec_ref", ""),
            "wire_shape": getattr(warning, "wire_shape", None),
        }
    return redact_nested_secrets(raw, known_secrets)


def serialize_attempt_for_db(attempt: Any, *, known_secrets: Iterable[str] = ()) -> dict[str, Any]:
    get = (lambda k, d=None: attempt.get(k, d)) if isinstance(attempt, Mapping) else (lambda k, d=None: getattr(attempt, k, d))
    err_msg = redact_secrets(str(get("error_message", "") or ""), known_secrets=clean_secret_list(known_secrets))
    ws_obj = get("error_wire_shape", None)
    ws_str = cap_json_bytes(ws_obj if ws_obj is not None else str(get("error_wire_shape_json", "") or ""), known_secrets=known_secrets)
    ws_out = redact_nested_secrets(copy.deepcopy(ws_obj), known_secrets) if ws_obj is not None else None
    warns = [serialize_warning_dict(w, known_secrets=known_secrets) for w in (get("warnings", ()) or ())]
    return {
        "attempt_no": int(get("attempt_no", 0) or 0), "attempt_uid": str(get("attempt_uid", "") or ""),
        "leg_id": str(get("leg_id", "") or ""), "provider_id": str(get("provider_id", "") or ""),
        "credential_id": get("credential_id", None), "model_id": str(get("model_id", "") or ""),
        "request_model": str(get("request_model", "") or get("model_id", "") or ""),
        "key_fingerprint": str(get("key_fingerprint", "") or ""), "key_masked": str(get("key_masked", "") or ""),
        "dst_proto": str(get("dst_proto", "") or ""),
        "attempt_kind": str(get("attempt_kind", "upstream_call") or "upstream_call"),
        "upstream_url": str(get("upstream_url", "") or ""), "status_code": get("status_code", None),
        "error_class": get("error_class", None), "error_code": str(get("error_code", "") or ""),
        "error_message": err_msg[:MAX_ERROR_MSG_CHARS], "gate_reason": str(get("gate_reason", "") or ""),
        "script_action": str(get("script_action", "") or ""), "cap_reached": bool(get("cap_reached", False)),
        "matched_window_id": str(get("matched_window_id", "") or ""),
        "provider_request_id": str(get("provider_request_id", "") or ""),
        "latency_ms": float(get("latency_ms", 0.0) or 0.0), "timestamp": float(get("timestamp", 0.0) or 0.0),
        "input_tokens": int(get("input_tokens", 0) or 0), "cached_tokens": int(get("cached_tokens", 0) or 0),
        "cache_write_tokens": int(get("cache_write_tokens", 0) or 0),
        "reasoning_tokens": int(get("reasoning_tokens", 0) or 0), "output_tokens": int(get("output_tokens", 0) or 0),
        "total_tokens": int(get("total_tokens", 0) or 0), "cost_vnd": float(get("cost_vnd", 0.0) or 0.0),
        "official_cost_vnd": float(get("official_cost_vnd", 0.0) or 0.0),
        "saved_vnd": float(get("saved_vnd", 0.0) or 0.0),
        "billing_certainty": str(get("billing_certainty", "exact") or "exact"),
        "is_off_peak": bool(get("is_off_peak", False)), "peak_multiplier": float(get("peak_multiplier", 1.0) or 1.0),
        "pricing_snapshot_json": str(get("pricing_snapshot_json", "") or ""),
        "recovered": bool(get("recovered", False)), "action_suffix": str(get("action_suffix", "") or ""),
        "warnings": warns, "warnings_count": int(get("warnings_count", len(warns)) or len(warns)),
        "error_wire_shape": ws_out, "error_wire_shape_json": ws_str,
    }
