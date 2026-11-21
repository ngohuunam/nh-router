"""[ATOM] db/db_atoms/repo_sessions_and_attempts — Ghi sessions, request_logs (no client_token) & request_attempts.
CLI: internal (via proxy Data Plane) | Tool: none | Spec: BACKEND-PLAN.md §4 (BR-02, BI-05, BI-08)
Tx: participant | Inputs: (conn: sqlite3.Connection, ...) -> Outputs: int | dict | None"""
from __future__ import annotations

import json
import sqlite3
import time
from typing import Any


def get_session(conn: sqlite3.Connection, session_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    return dict(row) if row else None


def upsert_session(conn: sqlite3.Connection, data: dict[str, Any]) -> None:
    conn.execute(
        """INSERT INTO sessions (
            session_id, prefix_hash, last_prompt_tokens, last_output_tokens, is_stale,
            consecutive_errors, total_requests, last_active_ts, turn_counter,
            last_user_prompt_hash, last_turn_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(session_id) DO UPDATE SET
            prefix_hash = excluded.prefix_hash,
            last_prompt_tokens = excluded.last_prompt_tokens,
            last_output_tokens = excluded.last_output_tokens,
            is_stale = excluded.is_stale,
            consecutive_errors = excluded.consecutive_errors,
            total_requests = excluded.total_requests,
            last_active_ts = excluded.last_active_ts,
            turn_counter = excluded.turn_counter,
            last_user_prompt_hash = excluded.last_user_prompt_hash,
            last_turn_id = excluded.last_turn_id""",
        (
            data["session_id"], data.get("prefix_hash", ""),
            int(data.get("last_prompt_tokens", 0)), int(data.get("last_output_tokens", 0)),
            1 if data.get("is_stale") else 0, int(data.get("consecutive_errors", 0)),
            int(data.get("total_requests", 1)), float(data.get("last_active_ts", time.time())),
            int(data.get("turn_counter", 1)), data.get("last_user_prompt_hash", ""),
            data.get("last_turn_id", ""),
        ),
    )


def insert_request_with_attempts(
    conn: sqlite3.Connection,
    log_data: dict[str, Any],
    attempts: list[dict[str, Any]],
) -> int:
    """Ghi một request_log (cộng dồn chi phí từ attempts) cùng toàn bộ request_attempts."""
    req_id = log_data["request_id"]
    sess_id = (log_data.get("session_id") or "").strip() or f"sess_{req_id}"
    turn_id = (log_data.get("turn_id") or "").strip() or f"single_{req_id}"

    # BI-05: Cộng dồn chi phí từ mọi attempt (kể cả attempt lỗi trước khi failover cứu được)
    sum_cost = sum(float(a.get("cost_vnd", 0.0)) for a in attempts)
    sum_official = sum(float(a.get("official_cost_vnd", 0.0)) for a in attempts)
    total_cost = float(log_data.get("cost_vnd", sum_cost)) if not attempts else sum_cost
    official_cost = float(log_data.get("official_cost_vnd", sum_official)) if not attempts else sum_official
    saved_vnd = max(0.0, official_cost - total_cost)

    in_tok = int(log_data.get("input_tokens", 0))
    cached_tok = int(log_data.get("cached_tokens", 0))
    out_tok = int(log_data.get("output_tokens", 0))
    total_tok = int(log_data.get("total_tokens", in_tok + cached_tok + out_tok))

    cur = conn.execute(
        """INSERT INTO request_logs (
            request_id, timestamp, session_id, turn_id, client_id, client_label,
            request_type, template_id, template_name, provider_id, leg_id, model_id,
            protocol, config_version, path_summary, path_full, outcome_category, status_code,
            final_error_class, final_error_message, input_tokens, cached_tokens,
            predicted_cached_tokens, output_tokens, total_tokens, cost_vnd, official_cost_vnd,
            saved_vnd, latency_ms, key_fingerprint, key_masked, is_off_peak, peak_multiplier,
            verification_status, verification_note, provider_request_id, client_request_id,
            prefix_hash, since_prev_request_s, user_prompt, route_reason
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            req_id, float(log_data.get("timestamp", time.time())), sess_id, turn_id,
            log_data.get("client_id", ""), log_data.get("client_label", ""),
            log_data["request_type"], log_data.get("template_id", ""),
            log_data.get("template_name", ""), log_data.get("provider_id", ""),
            log_data.get("leg_id", ""), log_data.get("model_id", ""),
            log_data.get("protocol", ""), int(log_data.get("config_version", 1)),
            log_data.get("path_summary", ""), log_data.get("path_full", ""),
            log_data["outcome_category"], int(log_data.get("status_code", 200)),
            log_data.get("final_error_class", ""), log_data.get("final_error_message", ""),
            in_tok, cached_tok, int(log_data.get("predicted_cached_tokens", -1)),
            out_tok, total_tok, total_cost, official_cost, saved_vnd,
            float(log_data.get("latency_ms", 0.0)), log_data.get("key_fingerprint", ""),
            log_data.get("key_masked", ""), 1 if log_data.get("is_off_peak") else 0,
            float(log_data.get("peak_multiplier", 1.0)),
            log_data.get("verification_status", "unverified"), log_data.get("verification_note", ""),
            log_data.get("provider_request_id", ""), log_data.get("client_request_id", ""),
            log_data.get("prefix_hash", ""), float(log_data.get("since_prev_request_s", -1.0)),
            log_data.get("user_prompt", ""), log_data.get("route_reason", ""),
        ),
    )
    log_row_id = int(cur.lastrowid or 0)
    for idx, att in enumerate(attempts, start=1):
        conn.execute(
            """INSERT INTO request_attempts (
                request_log_id, attempt_no, leg_id, provider_id, model_id,
                key_fingerprint, key_masked, attempt_kind, gate_reason, status_code,
                error_class, error_message, script_action, input_tokens, cached_tokens,
                output_tokens, cost_vnd, official_cost_vnd, saved_vnd, applied_pricing_json,
                provider_request_id, billing_certainty, latency_ms, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                log_row_id, int(att.get("attempt_no", idx)), att["leg_id"],
                att.get("provider_id", ""), att.get("model_id", ""),
                att.get("key_fingerprint", ""), att.get("key_masked", ""),
                att["attempt_kind"], att.get("gate_reason", ""),
                int(att.get("status_code", 0)), att.get("error_class", ""),
                att.get("error_message", ""), att.get("script_action", ""),
                int(att.get("input_tokens", 0)), int(att.get("cached_tokens", 0)),
                int(att.get("output_tokens", 0)), float(att.get("cost_vnd", 0.0)),
                float(att.get("official_cost_vnd", 0.0)), float(att.get("saved_vnd", 0.0)),
                json.dumps(att.get("applied_pricing", {}), ensure_ascii=False),
                att.get("provider_request_id", ""), att.get("billing_certainty", "exact"),
                float(att.get("latency_ms", 0.0)), float(att.get("timestamp", time.time())),
            ),
        )
    return log_row_id
