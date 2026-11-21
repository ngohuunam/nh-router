"""[ATOM] Bộ dịch SSE stream từ OpenAI /v1/responses sang OpenAI chat.completion.chunk.
CLI: N/A | Tool: N/A | Spec: ATOMIC-ARCHITECTURE-RULES.md §3
Tx: none | Inputs: SSE lines from /v1/responses -> Outputs: OpenAI SSE lines + token counters
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any


class ResponsesToOpenAIStreamTranslator:
    """Dịch SSE events của OpenAI /v1/responses sang chat.completion.chunk."""

    def __init__(self, model_id: str) -> None:
        self.model_id = model_id
        self.completion_id = f"chatcmpl-{uuid.uuid4().hex[:16]}"
        self.created = int(time.time())
        self.started = False
        self.tool_index = -1
        self.item_to_tool_idx: dict[str, int] = {}
        self.input_tokens = 0
        self.output_tokens = 0
        self.cached_tokens = 0

    def _chunk(self, delta: dict[str, Any], finish_reason: str | None = None) -> str:
        obj = {
            "id": self.completion_id,
            "object": "chat.completion.chunk",
            "created": self.created,
            "model": self.model_id,
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
        }
        return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"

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
            ev = json.loads(data_str)
        except Exception:
            return None

        ev_type = str(ev.get("type") or "")
        if ev_type == "response.created":
            resp = ev.get("response") or {}
            if resp.get("id"):
                self.completion_id = str(resp["id"])
            if not self.started:
                self.started = True
                return self._chunk({"role": "assistant", "content": ""})
            return None

        if ev_type == "response.output_text.delta":
            delta_txt = str(ev.get("delta") or "")
            self.output_tokens += max(1, len(delta_txt) // 4) if delta_txt else 0
            prefix = ""
            if not self.started:
                self.started = True
                prefix = self._chunk({"role": "assistant", "content": ""})
            return prefix + self._chunk({"content": delta_txt})

        if ev_type == "response.reasoning_summary_text.delta":
            r_txt = str(ev.get("delta") or "")
            self.output_tokens += max(1, len(r_txt) // 4) if r_txt else 0
            return self._chunk({"reasoning_content": r_txt})

        if ev_type == "response.output_item.added":
            item = ev.get("item") or {}
            if item.get("type") == "function_call":
                self.tool_index += 1
                item_id = str(item.get("id") or item.get("call_id") or self.tool_index)
                self.item_to_tool_idx[item_id] = self.tool_index
                return self._chunk({
                    "tool_calls": [{
                        "index": self.tool_index,
                        "id": str(item.get("call_id") or item_id),
                        "type": "function",
                        "function": {"name": str(item.get("name") or "tool"), "arguments": ""},
                    }]
                })
            return None

        if ev_type == "response.function_call_arguments.delta":
            item_id = str(ev.get("item_id") or "")
            t_idx = self.item_to_tool_idx.get(item_id, max(0, self.tool_index))
            delta_args = str(ev.get("delta") or "")
            return self._chunk({"tool_calls": [{"index": t_idx, "function": {"arguments": delta_args}}]})

        if ev_type == "response.completed":
            resp = ev.get("response") or {}
            u = resp.get("usage") or {}
            self.input_tokens = int(u.get("input_tokens") or self.input_tokens)
            self.output_tokens = int(u.get("output_tokens") or self.output_tokens)
            self.cached_tokens = int((u.get("input_tokens_details") or {}).get("cached_tokens") or self.cached_tokens)
            fr = "tool_calls" if self.tool_index >= 0 else "stop"
            return self._chunk({}, finish_reason=fr) + "data: [DONE]\n\n"
        return None
