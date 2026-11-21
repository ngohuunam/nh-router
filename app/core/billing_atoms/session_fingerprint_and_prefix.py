"""[ATOM] Tính session fingerprint và prefix hash để gom nhóm lượt prompt (Turn View).
CLI: nhctl logs turns --json | Tool: query_route_state | Spec: BACKEND-PLAN.md §8
Tx: none | Inputs: client_id, payload, headers -> Outputs: fingerprint & prefix_hash strings
"""

from __future__ import annotations

import hashlib
from typing import Any


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") in ("text", "input_text", "output_text"):
                parts.append(str(item.get("text") or ""))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(p for p in parts if p)
    return ""


def extract_client_session_hint(headers: dict[str, str] | None, payload: dict[str, Any]) -> str | None:
    """Lấy session hint từ header hoặc metadata nếu client có gửi."""
    if headers:
        for key in ("x-session-id", "x-claude-session-id", "x-conversation-id"):
            for hk, hv in headers.items():
                if hk.lower() == key and str(hv).strip():
                    return str(hv).strip()[:128]
    meta = payload.get("metadata")
    if isinstance(meta, dict):
        sid = meta.get("session_id") or meta.get("user_id")
        if sid and str(sid).strip():
            return str(sid).strip()[:128]
    return None


def compute_prefix_hash(payload: dict[str, Any]) -> str:
    """Hash system prompt + message đầu tiên để nhận diện prefix locality (cache hit)."""
    parts: list[str] = []
    sys_val = payload.get("system") or payload.get("instructions")
    if sys_val:
        parts.append(_extract_text(sys_val)[:512])
    msgs = payload.get("messages") or payload.get("input")
    if isinstance(msgs, list):
        for msg in msgs[:2]:
            if isinstance(msg, dict):
                parts.append(f"{msg.get('role', '')}:{_extract_text(msg.get('content'))[:512]}")
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def compute_session_fingerprint(
    client_id: str,
    endpoint: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> str:
    """Tính fingerprint ổn định cho một phiên hội thoại."""
    hint = extract_client_session_hint(headers, payload)
    if hint:
        base = f"{client_id}:{hint}"
    else:
        base = f"{client_id}:{endpoint}:{compute_prefix_hash(payload)}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:24]
