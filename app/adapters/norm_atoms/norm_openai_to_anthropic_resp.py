"""[ATOM] Chuyển đổi non-stream response từ OpenAI chat.completion sang Anthropic Message JSON.
CLI: N/A | Tool: N/A | Spec: ATOMIC-ARCHITECTURE-RULES.md §3
Tx: none | Inputs: OpenAI response dict, model_id -> Outputs: Anthropic message dict
"""

from __future__ import annotations

import json
import uuid
from typing import Any


def openai_to_anthropic_response(oai_resp: dict[str, Any], model_id: str) -> dict[str, Any]:
    """Chuyển OpenAI chat.completion JSON sang Anthropic /v1/messages JSON."""
    choice = (oai_resp.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    finish_reason = choice.get("finish_reason") or "stop"
    stop_map = {"stop": "end_turn", "length": "max_tokens", "tool_calls": "tool_use", "content_filter": "end_turn"}
    stop_reason = stop_map.get(finish_reason, "end_turn")

    blocks: list[dict[str, Any]] = []
    if message.get("reasoning_content"):
        blocks.append({"type": "thinking", "thinking": str(message["reasoning_content"])})
    if message.get("content"):
        blocks.append({"type": "text", "text": str(message["content"])})
    for tc in message.get("tool_calls") or []:
        fn = tc.get("function") or {}
        raw_args = fn.get("arguments") or "{}"
        try:
            parsed = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
        except Exception:
            parsed = {"raw": str(raw_args)}
        blocks.append({
            "type": "tool_use",
            "id": str(tc.get("id") or f"toolu_{uuid.uuid4().hex[:12]}"),
            "name": str(fn.get("name") or "tool"),
            "input": parsed,
        })
    if not blocks:
        blocks.append({"type": "text", "text": ""})

    usage = oai_resp.get("usage") or {}
    prompt_details = usage.get("prompt_tokens_details") or {}
    return {
        "id": str(oai_resp.get("id") or f"msg_{uuid.uuid4().hex[:16]}"),
        "type": "message",
        "role": "assistant",
        "model": model_id,
        "content": blocks,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {
            "input_tokens": int(usage.get("prompt_tokens") or 0),
            "output_tokens": int(usage.get("completion_tokens") or 0),
            "cache_read_input_tokens": int(prompt_details.get("cached_tokens") or 0),
        },
    }
