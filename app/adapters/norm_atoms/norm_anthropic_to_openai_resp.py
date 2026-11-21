"""[ATOM] Chuyển đổi non-stream response từ Anthropic /v1/messages sang OpenAI chat.completion JSON.
CLI: N/A | Tool: N/A | Spec: ATOMIC-ARCHITECTURE-RULES.md §3
Tx: none | Inputs: Anthropic response dict, model_id -> Outputs: OpenAI chat.completion dict
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any


def anthropic_to_openai_response(anth_resp: dict[str, Any], model_id: str) -> dict[str, Any]:
    """Chuyển Anthropic /v1/messages JSON sang OpenAI chat.completion JSON."""
    text_parts: list[str] = []
    thinking_parts: list[str] = []
    tool_calls: list[dict[str, Any]] = []

    for blk in anth_resp.get("content") or []:
        if not isinstance(blk, dict):
            continue
        bt = blk.get("type")
        if bt == "text":
            text_parts.append(str(blk.get("text") or ""))
        elif bt == "thinking":
            thinking_parts.append(str(blk.get("thinking") or ""))
        elif bt == "tool_use":
            tool_calls.append({
                "id": str(blk.get("id") or f"call_{uuid.uuid4().hex[:12]}"),
                "type": "function",
                "function": {
                    "name": str(blk.get("name") or "tool"),
                    "arguments": json.dumps(blk.get("input") or {}, ensure_ascii=False),
                },
            })

    stop_map = {"end_turn": "stop", "max_tokens": "length", "tool_use": "tool_calls", "stop_sequence": "stop"}
    finish_reason = stop_map.get(str(anth_resp.get("stop_reason") or "end_turn"), "stop")
    message: dict[str, Any] = {"role": "assistant", "content": "\n".join(text_parts)}
    if thinking_parts:
        message["reasoning_content"] = "\n".join(thinking_parts)
    if tool_calls:
        message["tool_calls"] = tool_calls

    u = anth_resp.get("usage") or {}
    in_tok = int(u.get("input_tokens") or 0)
    out_tok = int(u.get("output_tokens") or 0)
    cached = int(u.get("cache_read_input_tokens") or 0)

    return {
        "id": str(anth_resp.get("id") or f"chatcmpl-{uuid.uuid4().hex[:16]}"),
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model_id,
        "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
        "usage": {
            "prompt_tokens": in_tok,
            "completion_tokens": out_tok,
            "total_tokens": in_tok + out_tok,
            "prompt_tokens_details": {"cached_tokens": cached},
        },
    }
