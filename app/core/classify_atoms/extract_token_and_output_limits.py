"""[ATOM] core/classify_atoms/extract_token_and_output_limits — Đọc max_output_tokens (BR-09) & ước lượng context.
CLI: internal (via classify_request_type & simulate) | Tool: none | Spec: BACKEND-PLAN.md §5.1 (BR-09)
Tx: none | Inputs: (payload: dict) -> Outputs: tuple[int, Optional[int]]"""
from __future__ import annotations

import json
from typing import Any


def extract_requested_max_output(payload: dict[str, Any]) -> int | None:
    """Đọc max_output_tokens (Responses), max_completion_tokens, hoặc max_tokens; giữ None nếu không truyền."""
    for key in ("max_output_tokens", "max_completion_tokens", "max_tokens"):
        if key in payload and payload[key] is not None:
            try:
                return int(payload[key])
            except (TypeError, ValueError):
                return None
    return None


def estimate_context_tokens(payload: dict[str, Any]) -> int:
    """Ước lượng nhanh số token ngữ cảnh từ system + messages/input + tools (~3.5 chars/token)."""
    chars = 0
    for key in ("system", "instructions", "prompt"):
        val = payload.get(key)
        if val:
            chars += len(val) if isinstance(val, str) else len(json.dumps(val, ensure_ascii=False))
    for msg_key in ("messages", "input"):
        msgs = payload.get(msg_key)
        if isinstance(msgs, list):
            chars += len(json.dumps(msgs, ensure_ascii=False))
        elif isinstance(msgs, str):
            chars += len(msgs)
    for tool_key in ("tools", "functions"):
        tools = payload.get(tool_key)
        if tools:
            chars += len(json.dumps(tools, ensure_ascii=False))
    return max(0, int(chars / 3.5))
