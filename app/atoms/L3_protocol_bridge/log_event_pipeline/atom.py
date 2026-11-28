"""[ATOM] L3_protocol_bridge/log_event_pipeline — Runtime JSONL logging handlers, PB record capture, and audit helpers
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: logging.LogRecord, DataDir, runtime events -> Outputs: rotating JSONL handlers, redacted DB events
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
from collections.abc import Iterable, Mapping
from contextlib import suppress
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from protocol_bridge import LOGGER_NAME

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.log_correlation import (
    MAX_ERROR_MSG_CHARS,
    get_active_secrets,
    get_log_context,
    record_context_event,
    utc_iso_ms,
)
from app.atoms.L1_persistence.repo_logs_diagnostics import insert_diagnostic_events
from app.atoms.L1_persistence.sqlite_log_writer import get_active_log_writer, write_system_event_sync
from app.atoms.L1_persistence.sqlite_tx import DbPath, resolve_db_path, transaction
from app.atoms.L3_protocol_bridge.log_event_codec import (
    REQUEST_COERCION_CODES,
    SIDECAR_LIFECYCLE_CODES,
    SIDECAR_SECURITY_CODES,
    bridge_warning_dedupe_key,
    cap_json_bytes,
    classify_bridge_code,
    redact_nested_secrets,
    serialize_attempt_for_db,
    serialize_warning_dict,
)


_CAPTURE_STATE = threading.local()


class BridgeJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        secrets = get_active_secrets()
        ctx = get_log_context()
        payload: dict[str, Any] = {
            "ts_utc": utc_iso_ms(record.created), "level": record.levelname, "logger": record.name,
            "message": redact_secrets(record.getMessage(), known_secrets=secrets)[:MAX_ERROR_MSG_CHARS],
        }
        if record.exc_info:
            with suppress(Exception):
                payload["exception"] = redact_secrets(self.formatException(record.exc_info), known_secrets=secrets)[
                    :MAX_ERROR_MSG_CHARS
                ]
        if ctx is not None:
            for k in ("request_id", "trace_id", "attempt_no", "attempt_uid", "leg_id", "provider_id"):
                if (val := getattr(ctx, k, None)) not in (None, ""):
                    payload[k] = val
        if isinstance((drift := getattr(record, "pb_drift", None)), Mapping):
            payload.update(redact_nested_secrets(drift, secrets))
        else:
            for k in ("code", "field", "spec_ref", "wire_shape"):
                val = getattr(record, f"pb_{k}", None)
                if val in (None, ""):
                    val = getattr(record, k, None)
                if val not in (None, ""):
                    payload[k] = redact_nested_secrets(val, secrets)
        return json.dumps(payload, ensure_ascii=False, default=str)


class BridgeRecordCaptureHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        if getattr(_CAPTURE_STATE, "busy", False) or getattr(record, "pb_drift", None) is not None:
            return
        code = str(getattr(record, "pb_code", None) or getattr(record, "code", "") or "")
        if code in SIDECAR_LIFECYCLE_CODES:
            return
        ctx = get_log_context()
        is_pb_warn = record.name.startswith(LOGGER_NAME) and record.levelno >= logging.WARNING
        if ctx is None and code not in SIDECAR_SECURITY_CODES and not is_pb_warn:
            return
        wire_shape = getattr(record, "pb_wire_shape", None)
        if wire_shape is None:
            wire_shape = getattr(record, "wire_shape", None)
        sev, cat = classify_bridge_code(code, has_wire_shape=wire_shape is not None, stage=ctx.stage if ctx else "response")
        fld = str(getattr(record, "pb_field", None) or getattr(record, "field", "") or "")
        sref = str(getattr(record, "pb_spec_ref", None) or getattr(record, "spec_ref", "") or "")
        msg = redact_secrets(record.getMessage(), known_secrets=get_active_secrets())[:MAX_ERROR_MSG_CHARS]
        ev = {
            "ts_utc": utc_iso_ms(record.created), "severity": sev if record.levelno < logging.ERROR else "ERROR",
            "category": cat, "event_code": code or "protocol_bridge_log", "source": record.name, "field": fld,
            "spec_ref": sref, "message_redacted": msg,
            "wire_shape": redact_nested_secrets(wire_shape) if wire_shape is not None else None,
        }
        dk = bridge_warning_dedupe_key(ev["event_code"], fld, ev["wire_shape"], ctx.attempt_no if ctx else None)
        record_context_event(ev, dedupe_key=dk)
        if ctx is None and (writer := get_active_log_writer()) is not None:
            _CAPTURE_STATE.busy = True
            try:
                emit_system_event(
                    writer.db_path, severity=ev["severity"], category=cat, event_code=ev["event_code"],
                    component=record.name, message=msg,
                    details={"field": fld, "spec_ref": sref, "wire_shape": ev["wire_shape"]},
                )
            finally:
                _CAPTURE_STATE.busy = False


class _NhManagedFileHandler(RotatingFileHandler):
    pass


_HANDLER_LOCK = threading.RLock()
_BASE_APP_LEVEL: int | None = None


def _parse_log_level(level: str | int | None) -> int:
    if isinstance(level, int) and not isinstance(level, bool):
        return level
    name = str(level or "INFO").strip().upper()
    val = getattr(logging, name, logging.INFO)
    return val if isinstance(val, int) else logging.INFO


def detach_runtime_file_handlers() -> None:
    global _BASE_APP_LEVEL
    with _HANDLER_LOCK:
        for lname in ("app", LOGGER_NAME):
            lgr = logging.getLogger(lname)
            for h in list(lgr.handlers):
                if isinstance(h, _NhManagedFileHandler):
                    lgr.removeHandler(h)
                    with suppress(Exception):
                        h.close()
        if _BASE_APP_LEVEL is not None:
            logging.getLogger("app").setLevel(_BASE_APP_LEVEL)
            _BASE_APP_LEVEL = None


def attach_runtime_file_handlers(
    data_dir: Path | str, *, level: str = "INFO", max_bytes: int = 10 * 1024 * 1024, backup_count: int = 5,
) -> tuple[Path, Path]:
    global _BASE_APP_LEVEL
    eff_level = _parse_log_level(level)
    log_dir = Path(data_dir) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    main_p, err_p = log_dir / "nh-router.jsonl", log_dir / "nh-router-error.jsonl"
    fmt = BridgeJsonFormatter()
    mb, bc = max(1024, int(max_bytes)), max(1, int(backup_count))
    with _HANDLER_LOCK:
        detach_runtime_file_handlers()
        h_main = _NhManagedFileHandler(main_p, maxBytes=mb, backupCount=bc, encoding="utf-8")
        h_main.setLevel(eff_level)
        h_main.setFormatter(fmt)
        try:
            h_err = _NhManagedFileHandler(err_p, maxBytes=mb, backupCount=bc, encoding="utf-8")
        except Exception:
            with suppress(Exception):
                h_main.close()
            raise
        h_err.setLevel(logging.WARNING)
        h_err.setFormatter(fmt)
        app_lgr = logging.getLogger("app")
        if _BASE_APP_LEVEL is None:
            _BASE_APP_LEVEL = app_lgr.level
        app_lgr.setLevel(eff_level)
        for lname in ("app", LOGGER_NAME):
            lgr = logging.getLogger(lname)
            lgr.addHandler(h_main)
            lgr.addHandler(h_err)
    return main_p, err_p


def _writer_for_db(db_path: DbPath | None) -> Any | None:
    if db_path is None or isinstance(db_path, sqlite3.Connection):
        return None
    if (writer := get_active_log_writer()) is None:
        return None
    return writer if resolve_db_path(writer.db_path) == resolve_db_path(db_path) else None


def emit_system_event(
    db_path: DbPath | None, *, severity: str = "INFO", category: str = "lifecycle", event_code: str,
    component: str, message: str = "", details: Mapping[str, Any] | None = None, known_secrets: Iterable[str] = (),
) -> bool:
    ev = redact_nested_secrets(
        {
            "ts_utc": utc_iso_ms(), "severity": str(severity or "INFO").upper(), "category": category,
            "event_code": event_code, "component": component, "message_redacted": message,
            "details": details,
        },
        known_secrets,
    )
    if (writer := _writer_for_db(db_path)) is not None and writer.enqueue_system_event(ev):
        return True
    return False if db_path is None else write_system_event_sync(db_path, ev, known_secrets=known_secrets)


def record_http_rejection(
    *, db_path: DbPath | None, status_code: int, event_code: str, source: str, message: str = "",
    request_id: str = "", trace_id: str = "", client_id: str = "", path: str = "", method: str = "",
    known_secrets: Iterable[str] = (),
) -> bool:
    ev = redact_nested_secrets(
        {
            "ts_utc": utc_iso_ms(), "severity": "WARNING" if int(status_code) < 500 else "ERROR",
            "category": "http_security", "event_code": event_code, "source": source, "request_id": request_id,
            "trace_id": trace_id, "client_id": client_id, "message_redacted": message,
            "context": {"status_code": int(status_code), "method": method, "path": path},
        },
        known_secrets,
    )
    if (writer := _writer_for_db(db_path)) is not None and writer.enqueue_diagnostic_event(ev):
        return True
    if db_path is None:
        return False
    try:
        with transaction(db_path) as conn:
            insert_diagnostic_events(conn, [ev], known_secrets=known_secrets)
        return True
    except Exception:
        return False


def audit_control_mutation(
    *, db_path: DbPath | None, actor: str, action: str, target_type: str, target_id: str = "",
    summary: Any = None, known_secrets: Iterable[str] = (),
) -> bool:
    return emit_system_event(
        db_path, severity="INFO", category="control_audit", event_code="NH_CTRL_MUTATION",
        component=f"http.{target_type}", message=f"{actor} {action} {target_type} {target_id}".strip(),
        details={"actor": actor, "action": action, "target_type": target_type, "target_id": target_id, "summary": summary},
        known_secrets=known_secrets,
    )
