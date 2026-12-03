"""[ATOM] L1_persistence/repo_logs_write — Request, attempt, and session SQLite log writers
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, log_data, attempts -> Outputs: int | None
"""
from __future__ import annotations

import json
import math
import sqlite3
import time
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from app.atoms.L0_foundation.crypto_aead import redact_secrets
_IDENTITY_FIELDS = frozenset('request_id trace_id session_id turn_id client_id provider_id leg_id template_id key_fingerprint'.split())
_ERR_OUTCOMES = ("final_error", "gate_blocked_all")
_EMPTY_STR_COLS = (
    "client_id",
    "client_label",
    "template_id",
    "template_name",
    "provider_id",
    "leg_id",
    "model_id",
    "src_proto",
    "protocol",
    "final_error_class",
    "key_fingerprint",
    "key_masked",
    "verification_note",
    "provider_request_id",
    "client_request_id",
    "prefix_hash",
    "user_prompt",
    "route_reason",
    "trace_id",
    "session_source",
    "turn_source",
)
_ZERO_INT_COLS = (
    "input_tokens",
    "cached_tokens",
    "cache_write_tokens",
    "reasoning_tokens",
    "output_tokens",
    "is_off_peak",
    "warning_count",
    "drift_count",
    "prior_session_turns",
)
_ZERO_FLOAT_COLS = ("cost_vnd", "official_cost_vnd", "saved_vnd", "latency_ms")
_LOG_DEFAULTS: dict[str, Any] = {
    **dict.fromkeys(_EMPTY_STR_COLS, ""),
    **dict.fromkeys(_ZERO_INT_COLS, 0),
    **dict.fromkeys(_ZERO_FLOAT_COLS, 0.0),
    "config_version": 1,
    "status_code": 200,
    "predicted_cached_tokens": -1,
    "peak_multiplier": 1.0,
    "verification_status": "unverified",
    "billing_certainty": "exact",
    "since_prev_request_s": -1.0,
}

_UPSERT_SESSION_SQL = (
    "INSERT INTO sessions (session_id, prefix_hash, last_prompt_tokens, last_output_tokens, "
    "is_stale, consecutive_errors, total_requests, last_active_ts, turn_counter, "
    "last_user_prompt_hash, last_turn_id) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?) "
    "ON CONFLICT(session_id) DO UPDATE SET "
    "prefix_hash = CASE WHEN excluded.prefix_hash != '' THEN excluded.prefix_hash ELSE sessions.prefix_hash END, "
    "last_prompt_tokens = excluded.last_prompt_tokens, "
    "last_output_tokens = excluded.last_output_tokens, "
    "is_stale = excluded.is_stale, "
    "consecutive_errors = excluded.consecutive_errors, "
    "total_requests = sessions.total_requests + 1, "
    "last_active_ts = MAX(sessions.last_active_ts, excluded.last_active_ts), "
    "turn_counter = CASE WHEN ? IS NOT NULL THEN excluded.turn_counter ELSE sessions.turn_counter END, "
    "last_user_prompt_hash = CASE WHEN excluded.last_user_prompt_hash != '' "
    "THEN excluded.last_user_prompt_hash ELSE sessions.last_user_prompt_hash END, "
    "last_turn_id = CASE WHEN excluded.last_turn_id != '' THEN excluded.last_turn_id ELSE sessions.last_turn_id END"
)

_INSERT_ATTEMPT_SQL = (
    "INSERT INTO request_attempts (request_log_id, attempt_no, leg_id, provider_id, model_id, "
    "key_fingerprint, key_masked, attempt_kind, gate_reason, status_code, error_class, "
    "error_message, script_action, input_tokens, cached_tokens, cache_write_tokens, "
    "reasoning_tokens, output_tokens, cost_vnd, official_cost_vnd, saved_vnd, "
    "applied_pricing_json, provider_request_id, billing_certainty, latency_ms, timestamp, "
    "attempt_uid, dst_proto, error_code, error_wire_shape_json, warnings_count, cap_reached, "
    "matched_window_id, recovered) "
    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
)


def _ts(now: float | None) -> float:
    return time.time() if now is None else float(now)


def _rows(cur: sqlite3.Cursor) -> list[dict[str, Any]]:
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _norm_path(s: str) -> str:
    return s.replace(" → ", " -> ").strip()


def _att_int(att: Mapping[str, Any], key: str, default: int = 0) -> int:
    val = att.get(key)
    return default if val is None else int(val)


def _att_flt(att: Mapping[str, Any], key: str, default: float = 0.0) -> float:
    val = att.get(key)
    if val is None or isinstance(val, bool):
        return default
    try:
        f = float(val)
    except (TypeError, ValueError):
        return default
    return f if math.isfinite(f) else default


def _att_str(att: Mapping[str, Any], key: str, default: str = "") -> str:
    val = att.get(key)
    return default if val is None else str(val)


def upsert_session(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    prefix_hash: str = "",
    last_prompt_tokens: int = 0,
    last_output_tokens: int = 0,
    is_stale: bool = False,
    consecutive_errors: int = 0,
    last_active_ts: float | None = None,
    turn_counter: int | None = None,
    last_user_prompt_hash: str = "",
    last_turn_id: str = "",
) -> None:
    ts = _ts(last_active_ts)
    tc = 0 if turn_counter is None else int(turn_counter)
    conn.execute(
        _UPSERT_SESSION_SQL,
        (
            session_id,
            prefix_hash,
            int(last_prompt_tokens),
            int(last_output_tokens),
            1 if is_stale else 0,
            int(consecutive_errors),
            ts,
            tc,
            last_user_prompt_hash,
            last_turn_id,
            turn_counter,
        ),
    )

def record_request_log(
    conn: sqlite3.Connection,
    log_data: Mapping[str, Any],
    attempts: Sequence[Mapping[str, Any]] = (),
    *,
    known_secrets: Iterable[str] = (),
) -> int:
    req_id = str(log_data.get("request_id") or "").strip()
    if not req_id:
        raise ValueError("request_id is required")
    secrets_t = tuple(known_secrets)
    sid = str(log_data.get("session_id") or "").strip() or f"sess_{req_id}"
    tid = str(log_data.get("turn_id") or "").strip() or f"single_{req_id}"
    ts = _att_flt(log_data, "timestamp", time.time())
    inp = int(0 if (raw_inp := log_data.get("input_tokens")) is None else raw_inp)
    out = int(0 if (raw_out := log_data.get("output_tokens")) is None else raw_out)
    ps = _norm_path(str(log_data.get("path_summary") or "")) or " -> ".join(
        str(a.get("leg_id") or "") for a in attempts if a.get("leg_id")
    )
    row = {
        **{k: v if (val := log_data.get(k)) is None else val for k, v in _LOG_DEFAULTS.items()},
        "request_id": req_id,
        "timestamp": ts,
        **{k: _att_flt(log_data, k, float(_LOG_DEFAULTS[k])) for k in (*_ZERO_FLOAT_COLS, "peak_multiplier", "since_prev_request_s")},
        "session_id": sid,
        "turn_id": tid,
        "request_type": str(log_data.get("request_type") or "TEXT_TOOL"),
        "path_summary": ps,
        "path_full": _norm_path(str(log_data.get("path_full") or "")) or ps,
        "outcome_category": str(log_data.get("outcome_category") or "success"),
        "final_error_message": redact_secrets(
            str(log_data.get("final_error_message") or ""),
            known_secrets=secrets_t,
        ),
        "user_prompt": redact_secrets(
            str(log_data.get("user_prompt") or ""),
            known_secrets=secrets_t,
        ),
        "input_tokens": inp,
        "output_tokens": out,
        "total_tokens": inp + out,
    }
    for key, value in row.items():
        row[key] = (redact_secrets(value, known_secrets=secrets_t)
                    if isinstance(value, str) and key not in _IDENTITY_FIELDS else value)
    cols_sql = ", ".join(row)
    placeholders = ",".join("?" * len(row))
    cur = conn.execute(f"INSERT INTO request_logs ({cols_sql}) VALUES ({placeholders})", tuple(row.values()))
    log_pk = int(cur.lastrowid)
    for idx, att in enumerate(attempts, 1):
        ap = att.get("applied_pricing_json", "{}")
        ap_str = json.dumps(dict(ap)) if isinstance(ap, Mapping) else str(ap or "{}")
        ews = att.get("error_wire_shape_json", "")
        ews_str = json.dumps(ews, ensure_ascii=False) if isinstance(ews, (Mapping, list)) else str(ews or "")
        err_msg = redact_secrets(str(att.get("error_message") or ""), known_secrets=secrets_t)
        conn.execute(
            _INSERT_ATTEMPT_SQL,
            (
                log_pk, _att_int(att, "attempt_no", idx), _att_str(att, "leg_id"),
                _att_str(att, "provider_id"), _att_str(att, "model_id"),
                _att_str(att, "key_fingerprint"), _att_str(att, "key_masked"),
                _att_str(att, "attempt_kind", "upstream_call"), _att_str(att, "gate_reason"),
                _att_int(att, "status_code"), _att_str(att, "error_class"), err_msg,
                _att_str(att, "script_action"), _att_int(att, "input_tokens"),
                _att_int(att, "cached_tokens"), _att_int(att, "cache_write_tokens"),
                _att_int(att, "reasoning_tokens"), _att_int(att, "output_tokens"),
                _att_flt(att, "cost_vnd"), _att_flt(att, "official_cost_vnd"),
                _att_flt(att, "saved_vnd"), ap_str, _att_str(att, "provider_request_id"),
                _att_str(att, "billing_certainty", "exact"), _att_flt(att, "latency_ms"),
                _att_flt(att, "timestamp", ts), _att_str(att, "attempt_uid"),
                _att_str(att, "dst_proto"), _att_str(att, "error_code"), ews_str,
                _att_int(att, "warnings_count"), 1 if att.get("cap_reached") else 0,
                _att_str(att, "matched_window_id"), 1 if att.get("recovered") else 0,
            ),
        )
    prev_err = conn.execute("SELECT consecutive_errors FROM sessions WHERE session_id = ?", (sid,)).fetchone()
    c_err = (int(prev_err[0]) + 1 if prev_err else 1) if row["outcome_category"] in _ERR_OUTCOMES else 0
    upsert_session(
        conn,
        session_id=sid,
        prefix_hash=str(row["prefix_hash"]),
        last_prompt_tokens=inp,
        last_output_tokens=out,
        consecutive_errors=c_err,
        last_active_ts=ts,
        last_turn_id=tid,
    )
    return log_pk
