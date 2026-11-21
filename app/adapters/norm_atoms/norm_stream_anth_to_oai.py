"""[ATOM] Bộ dịch SSE stream từ Anthropic (/v1/messages) sang OpenAI chat.completion.chunk.
CLI: N/A | Tool: N/A | Spec: ATOMIC-ARCHITECTURE-RULES.md §3
Tx: none | Inputs: SSE lines from Anthropic -> Outputs: OpenAI SSE lines + token counters
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any


class AnthropicToOpenAIStreamTranslator:
    """Dịch từng dòng SSE Anthropic sang OpenAI chat.completion.chunk (giữ thinking & tool_calls)."""

    def __init__(self, model_id: str) -> None:
        self.model_id = model_id
        self.completion_id = f"chatcmpl-{uuid.uuid4().hex[:16]}"
        self.created = int(time.time())
        self.tool_index = -1
        self.output_tokens = 0
        self.input_tokens = 0
        self.cached_tokens = 0

    def _make_chunk(self, delta: dict[str, Any], finish_reason: str | None = None) -> str:
        chunk = {
            "id": self.completion_id,
            "object": "chat.completion.chunk",
            "created": self.created,
            "model": self.model_id,
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
        }
        return f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"

    def process_sse_line(self, line: str) -> str | None:
        line = line.strip()
        if not line:
            return None
        if line.startswith(":"):
            return f"{line}\n\n"
        if not line.startswith("data:"):
            return None
        data_str = line[5:].strip()
        if data_str == "[DONE]":
            return "data: [DONE]\n\n"
        try:
            event = json.loads(data_str)
        except Exception:
            return None

        ev_type = event.get("type")
        if ev_type == "message_start":
            msg = event.get("message") or {}
            if msg.get("id"):
                self.completion_id = str(msg["id"])
            u = msg.get("usage") or {}
            self.input_tokens = int(u.get("input_tokens") or 0)
            self.cached_tokens = int(u.get("cache_read_input_tokens") or 0)
            return self._make_chunk({"role": "assistant", "content": ""})

        if ev_type == "content_block_start":
            cb = event.get("content_block") or {}
            if cb.get("type") == "tool_use":
                self.tool_index += 1
                return self._make_chunk({
                    "tool_calls": [{
                        "index": self.tool_index,
                        "id": str(cb.get("id") or f"call_{self.tool_index}"),
                        "type": "function",
                        "function": {"name": str(cb.get("name") or ""), "arguments": ""},
                    }]
                })
            return None

        if ev_type == "content_block_delta":
            delta = event.get("delta") or {}
            dt = delta.get("type")
            if dt == "text_delta":
                txt = str(delta.get("text") or "")
                self.output_tokens += max(1, len(txt) // 4) if txt else 0
                return self._make_chunk({"content": txt})
            if dt == "thinking_delta":
                t_txt = str(delta.get("thinking") or "")
                self.output_tokens += max(1, len(t_txt) // 4) if t_txt else 0
                return self._make_chunk({"reasoning_content": t_txt})
            if dt == "input_json_delta":
                pjson = str(delta.get("partial_json") or "")
                self.output_tokens += max(1, len(pjson) // 4) if pjson else 0
                return self._make_chunk({
                    "tool_calls": [{
                        "index": max(0, self.tool_index),
                        "function": {"arguments": pjson},
                    }]
                })
            return None

        if ev_type == "message_delta":
            u = event.get("usage") or {}
            if u.get("output_tokens") is not None:
                self.output_tokens = int(u["output_tokens"])
            stop_reason = (event.get("delta") or {}).get("stop_reason") or "end_turn"
            stop_map = {"end_turn": "stop", "max_tokens": "length", "tool_use": "tool_calls"}
            return self._make_chunk({}, finish_reason=stop_map.get(stop_reason, "stop"))

        if ev_type == "message_stop":
            return "data: [DONE]\n\n"
        return None
