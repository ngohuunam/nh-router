"""[ATOM] Bộ dịch SSE stream từ OpenAI chat.completion.chunk sang Anthropic SSE events.
CLI: N/A | Tool: N/A | Spec: ATOMIC-ARCHITECTURE-RULES.md §3
Tx: none | Inputs: SSE lines from OpenAI -> Outputs: Anthropic SSE lines + token counters
"""

from __future__ import annotations

import json
import uuid
from typing import Any


class OpenAIToAnthropicStreamTranslator:
    """Dịch SSE OpenAI sang chuỗi event Anthropic (message_start -> content_block_* -> message_stop)."""

    def __init__(self, model_id: str) -> None:
        self.model_id = model_id
        self.msg_id = f"msg_{uuid.uuid4().hex[:16]}"
        self.started = False
        self.block_index = -1
        self.in_text_block = False
        self.open_tool_indices: dict[int, int] = {}
        self.input_tokens = 0
        self.output_tokens = 0
        self.cached_tokens = 0

    def _ev(self, event_name: str, data: dict[str, Any]) -> str:
        return f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    def _ensure_started(self) -> str:
        if self.started:
            return ""
        self.started = True
        return self._ev("message_start", {
            "type": "message_start",
            "message": {
                "id": self.msg_id,
                "type": "message",
                "role": "assistant",
                "model": self.model_id,
                "content": [],
                "stop_reason": None,
                "usage": {"input_tokens": self.input_tokens, "output_tokens": 0},
            },
        })

    def _close_text_block_if_open(self) -> str:
        if not self.in_text_block:
            return ""
        self.in_text_block = False
        return self._ev("content_block_stop", {"type": "content_block_stop", "index": self.block_index})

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
            out = self._close_text_block_if_open()
            for idx in list(self.open_tool_indices.values()):
                out += self._ev("content_block_stop", {"type": "content_block_stop", "index": idx})
            self.open_tool_indices.clear()
            out += self._ev("message_stop", {"type": "message_stop"})
            return out
        try:
            chunk = json.loads(data_str)
        except Exception:
            return None

        usage = chunk.get("usage")
        if isinstance(usage, dict):
            self.input_tokens = int(usage.get("prompt_tokens") or self.input_tokens)
            self.output_tokens = int(usage.get("completion_tokens") or self.output_tokens)
            details = usage.get("prompt_tokens_details") or {}
            self.cached_tokens = int(details.get("cached_tokens") or self.cached_tokens)

        choices = chunk.get("choices") or []
        if not choices:
            return None
        c0 = choices[0]
        delta = c0.get("delta") or {}
        finish_reason = c0.get("finish_reason")
        out = self._ensure_started()

        txt = delta.get("content")
        if txt:
            if not self.in_text_block:
                self.block_index += 1
                self.in_text_block = True
                out += self._ev("content_block_start", {
                    "type": "content_block_start",
                    "index": self.block_index,
                    "content_block": {"type": "text", "text": ""},
                })
            self.output_tokens += max(1, len(str(txt)) // 4)
            out += self._ev("content_block_delta", {
                "type": "content_block_delta",
                "index": self.block_index,
                "delta": {"type": "text_delta", "text": str(txt)},
            })

        for tc in delta.get("tool_calls") or []:
            t_idx = int(tc.get("index") or 0)
            if t_idx not in self.open_tool_indices:
                out += self._close_text_block_if_open()
                self.block_index += 1
                b_idx = self.block_index
                self.open_tool_indices[t_idx] = b_idx
                fn = tc.get("function") or {}
                out += self._ev("content_block_start", {
                    "type": "content_block_start",
                    "index": b_idx,
                    "content_block": {
                        "type": "tool_use",
                        "id": str(tc.get("id") or f"toolu_{t_idx}"),
                        "name": str(fn.get("name") or "tool"),
                        "input": {},
                    },
                })
            args_part = (tc.get("function") or {}).get("arguments")
            if args_part:
                out += self._ev("content_block_delta", {
                    "type": "content_block_delta",
                    "index": self.open_tool_indices[t_idx],
                    "delta": {"type": "input_json_delta", "partial_json": str(args_part)},
                })

        if finish_reason:
            out += self._close_text_block_if_open()
            for b_idx in list(self.open_tool_indices.values()):
                out += self._ev("content_block_stop", {"type": "content_block_stop", "index": b_idx})
            self.open_tool_indices.clear()
            stop_map = {"stop": "end_turn", "length": "max_tokens", "tool_calls": "tool_use"}
            out += self._ev("message_delta", {
                "type": "message_delta",
                "delta": {"stop_reason": stop_map.get(finish_reason, "end_turn"), "stop_sequence": None},
                "usage": {"output_tokens": self.output_tokens},
            })
        return out or None
