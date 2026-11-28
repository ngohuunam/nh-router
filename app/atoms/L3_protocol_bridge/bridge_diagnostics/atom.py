"""[ATOM] L3_protocol_bridge/bridge_diagnostics — Opt-in SDK logging, full warning serialization, and redacted error shapes
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: DiagnosticWarning, SidecarStore, raw HTTP error/body -> Outputs: JSON log handler, redacted summaries
"""
from __future__ import annotations

import json
import logging
import threading
from collections.abc import Iterable, Mapping, Sequence
from contextlib import nullcontext
from typing import Any

from protocol_bridge import LOGGER_NAME, DiagnosticWarning, SidecarStore, redact_error_summary, summarize_wire_shape

from app.atoms.L0_foundation.log_correlation import bind_log_context, get_log_context, record_context_event
from app.atoms.L1_persistence.sqlite_tx import DbPath
from app.atoms.L3_protocol_bridge.log_event_pipeline import (
    SIDECAR_LIFECYCLE_CODES, SIDECAR_SECURITY_CODES, BridgeJsonFormatter, BridgeRecordCaptureHandler,
    bridge_warning_dedupe_key, classify_bridge_code, emit_system_event, redact_nested_secrets,
)
from app.config import get_settings

_LOG_LOCK = threading.RLock()
_MANAGED_HANDLERS: list[logging.Handler] = []
_BASE_LEVEL: int | None = None
_BASE_PROPAGATE: bool | None = None


class BridgeManagedLogHandler(logging.StreamHandler[Any]):
    """Opt-in handler managed by bridge_diagnostics without colliding with SDK NullHandler."""


def _resolve_log_level(level: str | int | None, debug: bool | None) -> int:
    if debug is not None:
        return logging.DEBUG if debug else logging.WARNING
    if isinstance(level, int) and not isinstance(level, bool):
        return level
    name = str(level).strip().upper() if isinstance(level, str) and level.strip() else get_settings().bridge_log_level
    return int(getattr(logging, name, logging.WARNING))


def configure_bridge_observability(
    *, level: str | int | None = None, debug: bool | None = None, handler: logging.Handler | None = None,
) -> logging.Handler:
    global _BASE_LEVEL, _BASE_PROPAGATE
    eff_level = _resolve_log_level(level, debug)
    pb_log = logging.getLogger(LOGGER_NAME)
    with _LOG_LOCK:
        existing = [h for h in pb_log.handlers if isinstance(h, BridgeManagedLogHandler) or h in _MANAGED_HANDLERS]
        if not existing and _BASE_LEVEL is None:
            _BASE_LEVEL = pb_log.level
            _BASE_PROPAGATE = pb_log.propagate
        if handler is None:
            eff_handler: logging.Handler = existing[0] if existing else BridgeManagedLogHandler()
            if eff_handler.formatter is None:
                eff_handler.setFormatter(BridgeJsonFormatter())
        else:
            eff_handler = handler
            if eff_handler.formatter is None:
                eff_handler.setFormatter(BridgeJsonFormatter())
            for old_h in existing:
                if old_h is not eff_handler:
                    pb_log.removeHandler(old_h)
                    if old_h in _MANAGED_HANDLERS:
                        _MANAGED_HANDLERS.remove(old_h)
        eff_handler.setLevel(eff_level)
        if eff_handler not in pb_log.handlers:
            pb_log.addHandler(eff_handler)
        if eff_handler not in _MANAGED_HANDLERS:
            _MANAGED_HANDLERS.append(eff_handler)
        if not any(isinstance(h, BridgeRecordCaptureHandler) for h in pb_log.handlers):
            cap_h = BridgeRecordCaptureHandler()
            pb_log.addHandler(cap_h)
            _MANAGED_HANDLERS.append(cap_h)
        pb_log.setLevel(eff_level)
        pb_log.propagate = False
        return eff_handler


def teardown_bridge_observability() -> None:
    global _BASE_LEVEL, _BASE_PROPAGATE
    pb_log = logging.getLogger(LOGGER_NAME)
    with _LOG_LOCK:
        for h in list(pb_log.handlers):
            if isinstance(h, (BridgeManagedLogHandler, BridgeRecordCaptureHandler)) or h in _MANAGED_HANDLERS:
                pb_log.removeHandler(h)
        _MANAGED_HANDLERS.clear()
        if _BASE_LEVEL is not None:
            pb_log.setLevel(_BASE_LEVEL)
            _BASE_LEVEL = None
        if _BASE_PROPAGATE is not None:
            pb_log.propagate = _BASE_PROPAGATE
            _BASE_PROPAGATE = None


def serialize_warning(warning: DiagnosticWarning | Mapping[str, Any]) -> dict[str, Any]:
    if hasattr(warning, "to_dict"):
        raw = warning.to_dict()
        return dict(raw) if isinstance(raw, Mapping) else {"code": str(raw), "message": str(raw)}
    if isinstance(warning, Mapping):
        return dict(warning)
    return {
        "code": str(getattr(warning, "code", "") or ""), "message": str(getattr(warning, "message", str(warning))),
        "field": str(getattr(warning, "field", "") or ""), "spec_ref": str(getattr(warning, "spec_ref", "") or ""),
        "wire_shape": getattr(warning, "wire_shape", None),
    }


def serialize_warnings(warnings: Sequence[DiagnosticWarning | Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    return [serialize_warning(w) for w in warnings] if warnings else []


def emit_bridge_warnings(
    router_log: logging.Logger, warnings: Sequence[DiagnosticWarning | Mapping[str, Any]], *,
    request_id: str = "", leg_id: str = "", up_proto: str = "", model_id: str = "",
    stage: str = "response", known_secrets: Iterable[str] = (),
    attempt_no: int | None = None, attempt_uid: str = "", provider_id: str = "",
) -> list[dict[str, Any]]:
    secs = tuple(s for s in known_secrets if s)
    emitted: list[dict[str, Any]] = []
    ctx = get_log_context()
    eff_rid = request_id or (ctx.request_id if ctx else "")
    eff_lid = leg_id or (ctx.leg_id if ctx else "")
    eff_pid = provider_id or (ctx.provider_id if ctx else "")
    eff_ano = attempt_no if attempt_no is not None else (ctx.attempt_no if ctx else None)
    eff_uid = attempt_uid or (ctx.attempt_uid if ctx else "")
    if not eff_uid and eff_ano is not None and eff_rid:
        eff_uid = f"{eff_rid}:a{eff_ano}"
    ov = {k: v for k, v in (("request_id", eff_rid), ("leg_id", eff_lid), ("provider_id", eff_pid),
                           ("attempt_no", eff_ano), ("attempt_uid", eff_uid)) if v not in (None, "")}
    with (bind_log_context(**ov) if ov else nullcontext()):
        for w in warnings:
            rec = redact_nested_secrets(serialize_warning(w), secs)
            emitted.append(rec)
            code = str(rec.get("code") or "")
            sev, cat = classify_bridge_code(code, has_wire_shape=rec.get("wire_shape") is not None, stage=stage)
            router_log.log(
                logging.DEBUG if sev == "DEBUG" else logging.WARNING,
                "protocol_bridge_drift request_id=%s stage=%s leg=%s proto=%s model=%s code=%s",
                eff_rid, stage, eff_lid, up_proto, model_id, code, extra={"pb_drift": rec},
            )
            if code not in SIDECAR_LIFECYCLE_CODES:
                record_context_event({
                    "severity": sev, "category": cat, "event_code": code or "protocol_bridge_warning",
                    "source": f"protocol_bridge.{up_proto or stage}", "request_id": eff_rid,
                    "attempt_no": eff_ano, "attempt_uid": eff_uid, "leg_id": eff_lid, "provider_id": eff_pid,
                    "field": str(rec.get("field") or ""), "spec_ref": str(rec.get("spec_ref") or ""),
                    "message_redacted": str(rec.get("message") or ""), "wire_shape": rec.get("wire_shape"),
                    "context": {"up_proto": up_proto, "model_id": model_id, "stage": stage},
                }, dedupe_key=bridge_warning_dedupe_key(code, str(rec.get("field") or ""), rec.get("wire_shape"), eff_ano))
    return emitted


def emit_attempt_bridge_warnings(
    router_log: logging.Logger, attempts: Sequence[Any], *,
    fallback_warnings: Sequence[DiagnosticWarning | Mapping[str, Any]] = (),
    extra_last_warnings: Sequence[DiagnosticWarning | Mapping[str, Any]] = (),
    request_id: str = "", default_leg_id: str = "", default_up_proto: str = "",
    default_model_id: str = "", default_stage: str = "response", known_secrets: Iterable[str] = (),
) -> list[dict[str, Any]]:
    emitted: list[dict[str, Any]] = []
    has_att_w = False

    def _emit_for(ws: Sequence[DiagnosticWarning | Mapping[str, Any]], att: Any, stage_v: str) -> None:
        emitted.extend(emit_bridge_warnings(
            router_log, ws, request_id=request_id, leg_id=str(getattr(att, "leg_id", "") or default_leg_id),
            up_proto=str(getattr(att, "dst_proto", "") or default_up_proto), stage=stage_v,
            model_id=str(getattr(att, "model_id", "") or default_model_id), known_secrets=known_secrets,
            attempt_no=getattr(att, "attempt_no", None), attempt_uid=str(getattr(att, "attempt_uid", "") or ""),
            provider_id=str(getattr(att, "provider_id", "") or ""),
        ))

    for att in attempts:
        if att_w := (getattr(att, "warnings", None) or ()):
            has_att_w = True
            _emit_for(att_w, att, "stream" if getattr(att, "stream", False) else default_stage)
    last_a = attempts[-1] if attempts else None
    if not has_att_w and fallback_warnings:
        _emit_for(fallback_warnings, last_a, default_stage)
    if extra_last_warnings:
        _emit_for(extra_last_warnings, last_a, default_stage)
    return emitted


def drain_sidecar_warnings(sidecar: SidecarStore | None) -> tuple[DiagnosticWarning, ...]:
    fn = getattr(sidecar, "drain_warnings", None) if sidecar is not None else None
    return tuple(fn()) if callable(fn) else ()


def poll_sidecar_diagnostics(
    router_log: logging.Logger, sidecar: SidecarStore | None, *, db_path: DbPath | None = None,
) -> list[dict[str, Any]]:
    drained = drain_sidecar_warnings(sidecar)
    if not drained:
        return []
    emitted = emit_bridge_warnings(router_log, drained, leg_id="shared", up_proto="sidecar", model_id="-", stage="sidecar")
    if anomalies := [w for w in emitted if str(w.get("code") or "") in SIDECAR_SECURITY_CODES]:
        emit_system_event(db_path, severity="WARNING", category="sidecar_security", event_code="NH_SIDECAR_ANOMALY",
                          component="sidecar", message=f"Sidecar anomalies detected ({len(anomalies)})",
                          details={"warnings": anomalies})
    return emitted


def summarize_upstream_error(
    status_code: int, raw_body: Any, *, dst_proto: str = "", known_secrets: Iterable[str] = (),
) -> dict[str, Any]:
    return redact_nested_secrets(redact_error_summary(int(status_code), raw_body, dst_proto=dst_proto), known_secrets)


def summarize_unexpected_payload(raw_body: Any, *, known_secrets: Iterable[str] = ()) -> Any:
    return redact_nested_secrets(summarize_wire_shape(raw_body), known_secrets)


def _extract_content_type(headers: Mapping[str, str] | None) -> str:
    if not headers:
        return ""
    raw = headers.get("content-type")
    if raw is None:
        raw = next((v for k, v in headers.items() if str(k).lower() == "content-type"), None)
    return str(raw or "").split(";", 1)[0].strip().lower()


def is_sse_content_type(headers: Mapping[str, str] | None) -> bool:
    return _extract_content_type(headers) == "text/event-stream"


def has_explicit_non_sse_content_type(headers: Mapping[str, str] | None) -> bool:
    ct = _extract_content_type(headers)
    return bool(ct) and ct != "text/event-stream"


def build_non_sse_stream_warning(
    status_code: int, content_type: str, raw_body: bytes | str,
    *, dst_proto: str = "", known_secrets: Iterable[str] = (),
) -> tuple[DiagnosticWarning, dict[str, Any]]:
    raw_text = raw_body.decode("utf-8", errors="replace") if isinstance(raw_body, (bytes, bytearray)) else raw_body
    err_ws = summarize_upstream_error(status_code, raw_text, dst_proto=dst_proto, known_secrets=known_secrets)
    ct_clean = str(content_type or "").split(";", 1)[0].strip().lower() or "unknown"
    warn_shape = {**err_ws, "content_type": ct_clean}
    warn = DiagnosticWarning(
        code="sse_non_sse_content_type",
        message=f"Upstream streaming response returned non-SSE Content-Type {ct_clean!r}",
        field="content-type", spec_ref="ROUTER-CONFORMANCE-SPEC#RC09", wire_shape=warn_shape,
    )
    return warn, warn_shape
