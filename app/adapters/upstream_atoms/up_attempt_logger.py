"""[ATOM] Ghi log request, danh sách attempt và lượt prompt (Turn View) trong 1 transaction nguyên tử.
CLI: nhctl logs requests --json | Tool: N/A | Spec: BACKEND-PLAN.md §8
Tx: owner | Inputs: storage, log_data, attempts, turn_info -> Outputs: None
"""

from __future__ import annotations

import time
from typing import Any

from app.core.billing_atoms.turn_prompt_tracker import record_turn_event
from app.core.error_atoms.sanitize_secret_in_error import sanitize_error_message
from app.db.db_atoms.repo_sessions_and_attempts import insert_request_with_attempts
from app.db.storage import StorageManager


def flush_request_log_once(
    storage: StorageManager,
    *,
    log_data: dict[str, Any],
    attempts: list[dict[str, Any]],
    turn_info: dict[str, Any] | None = None,
) -> None:
    """Ghi request_logs + request_attempts + session vào SQLite (đảm bảo không lưu secret)."""
    req_id = str(log_data.get("request_id") or log_data.get("id") or "")
    clean_log = dict(log_data)
    clean_log["request_id"] = req_id
    clean_log.setdefault("timestamp", time.time())
    if "outcome_category" not in clean_log:
        st = str(clean_log.get("status") or "ok")
        clean_log["outcome_category"] = "success" if st == "ok" else "error"
    if "input_tokens" not in clean_log and "tokens_in" in clean_log:
        clean_log["input_tokens"] = int(clean_log["tokens_in"] or 0)
    if "output_tokens" not in clean_log and "tokens_out" in clean_log:
        clean_log["output_tokens"] = int(clean_log["tokens_out"] or 0)
    if clean_log.get("final_error_message"):
        clean_log["final_error_message"] = sanitize_error_message(str(clean_log["final_error_message"]))
    elif clean_log.get("error_summary"):
        clean_log["final_error_message"] = sanitize_error_message(str(clean_log["error_summary"]))

    clean_attempts: list[dict[str, Any]] = []
    for idx, att in enumerate(attempts, start=1):
        item = dict(att)
        item.setdefault("attempt_no", idx)
        item.setdefault("attempt_kind", "upstream_call")
        if item.get("error_message"):
            item["error_message"] = sanitize_error_message(str(item["error_message"]))
        clean_attempts.append(item)

    with storage.transaction() as conn:
        if turn_info:
            turn_id = record_turn_event(
                conn,
                session_id=str(turn_info["session_id"]),
                prefix_hash=str(turn_info.get("prefix_hash") or ""),
                prompt_preview=str(turn_info.get("prompt_preview") or ""),
                tokens_in=int(clean_log.get("input_tokens") or 0),
                tokens_out=int(clean_log.get("output_tokens") or 0),
                is_error=(clean_log["outcome_category"] != "success"),
            )
            clean_log["session_id"] = str(turn_info["session_id"])
            clean_log["turn_id"] = turn_id
            clean_log.setdefault("user_prompt", str(turn_info.get("prompt_preview") or ""))
        insert_request_with_attempts(conn, clean_log, clean_attempts)
