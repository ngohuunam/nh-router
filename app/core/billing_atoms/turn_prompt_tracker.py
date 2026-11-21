"""[ATOM] Theo dõi lượt prompt (Turn View) và cập nhật session vào SQLite.
CLI: nhctl logs turns --json | Tool: query_route_state | Spec: BACKEND-PLAN.md §8
Tx: participant | Inputs: conn, session/turn metadata -> Outputs: str turn_id
"""

from __future__ import annotations

import hashlib
import sqlite3
import time
from typing import Any

from app.db.db_atoms.repo_sessions_and_attempts import get_session, upsert_session


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out: list[str] = []
        for blk in content:
            if isinstance(blk, dict) and blk.get("type") in ("text", "input_text", "output_text"):
                out.append(str(blk.get("text") or ""))
            elif isinstance(blk, str):
                out.append(blk)
        return " ".join(out)
    return ""


def build_prompt_preview(payload: dict[str, Any], max_chars: int = 240) -> str:
    """Trích đoạn preview ngắn của message user cuối cùng, không lưu bí mật."""
    msgs = payload.get("messages") or payload.get("input")
    if isinstance(msgs, list):
        for msg in reversed(msgs):
            if isinstance(msg, dict) and msg.get("role") == "user":
                txt = " ".join(_text_of(msg.get("content")).split())
                if txt:
                    return txt[:max_chars]
    if isinstance(msgs, str):
        return " ".join(msgs.split())[:max_chars]
    return ""


def record_turn_event(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    prefix_hash: str,
    prompt_preview: str,
    tokens_in: int,
    tokens_out: int,
    is_error: bool = False,
) -> str:
    """Cập nhật bảng sessions và trả về turn_id cho request_logs."""
    existing = get_session(conn, session_id)
    prompt_hash = hashlib.sha256(prompt_preview.encode("utf-8")).hexdigest()[:16] if prompt_preview else ""
    if existing:
        same_prompt = bool(prompt_hash and existing.get("last_user_prompt_hash") == prompt_hash)
        turn_counter = int(existing.get("turn_counter") or 1) + (0 if same_prompt else 1)
        total_requests = int(existing.get("total_requests") or 0) + 1
        consecutive_errors = int(existing.get("consecutive_errors") or 0) + 1 if is_error else 0
    else:
        turn_counter = 1
        total_requests = 1
        consecutive_errors = 1 if is_error else 0

    turn_id = f"{session_id}:t{turn_counter}"
    upsert_session(
        conn,
        {
            "session_id": session_id,
            "prefix_hash": prefix_hash,
            "last_prompt_tokens": tokens_in,
            "last_output_tokens": tokens_out,
            "is_stale": 0,
            "consecutive_errors": consecutive_errors,
            "total_requests": total_requests,
            "last_active_ts": time.time(),
            "turn_counter": turn_counter,
            "last_user_prompt_hash": prompt_hash,
            "last_turn_id": turn_id,
        },
    )
    return turn_id
