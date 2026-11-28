"""[ATOM] L3_protocol_bridge/inbound_history_turns — Read-only 4-protocol prior model turn counter from inbound history
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: src_proto: str, payload: Mapping[str, Any] | None -> Outputs: int
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

_RESPONSES_ASSISTANT_TYPES: frozenset[str] = frozenset(
    {
        "reasoning",
        "function_call",
        "web_search_call",
        "file_search_call",
        "code_interpreter_call",
        "image_generation_call",
        "computer_call",
        "mcp_call",
        "custom_tool_call",
        "shell_call",
        "apply_patch_call",
        "local_shell_call",
        "tool_search_call",
        "mcp_approval_request",
    }
)


def _count_openai_chat_turns(payload: Mapping[str, Any]) -> int:
    msgs = payload.get("messages")
    if not isinstance(msgs, list) or not msgs:
        return 0
    count = sum(
        1 for m in msgs if isinstance(m, Mapping) and str(m.get("role") or "").strip().lower() == "assistant"
    )
    last = msgs[-1]
    if (
        isinstance(last, Mapping)
        and str(last.get("role") or "").strip().lower() == "assistant"
        and not last.get("tool_calls")
        and not last.get("function_call")
    ):
        count -= 1
    return max(0, count)


def _count_anthropic_turns(payload: Mapping[str, Any]) -> int:
    msgs = payload.get("messages")
    if not isinstance(msgs, list) or not msgs:
        return 0
    count = sum(
        1 for m in msgs if isinstance(m, Mapping) and str(m.get("role") or "").strip().lower() == "assistant"
    )
    last = msgs[-1]
    if isinstance(last, Mapping) and str(last.get("role") or "").strip().lower() == "assistant":
        content = last.get("content")
        has_tool_use = isinstance(content, list) and any(
            isinstance(blk, Mapping) and str(blk.get("type") or "").strip().lower() == "tool_use"
            for blk in content
        )
        if not has_tool_use:
            count -= 1
    return max(0, count)


def _count_gemini_turns(payload: Mapping[str, Any]) -> int:
    contents = payload.get("contents")
    if not isinstance(contents, list) or not contents:
        return 0
    count = sum(
        1 for c in contents if isinstance(c, Mapping) and str(c.get("role") or "").strip().lower() == "model"
    )
    last = contents[-1]
    if isinstance(last, Mapping) and str(last.get("role") or "").strip().lower() == "model":
        parts = last.get("parts")
        has_fc = isinstance(parts, list) and any(
            isinstance(p, Mapping) and (p.get("functionCall") is not None or p.get("function_call") is not None)
            for p in parts
        )
        if not has_fc:
            count -= 1
    return max(0, count)


def _classify_responses_item(item: Any) -> str:
    if not isinstance(item, Mapping):
        return "boundary"
    itype = str(item.get("type") or "").strip().lower()
    role = str(item.get("role") or "").strip().lower()
    if itype in ("", "message"):
        return "assistant_msg" if role == "assistant" else "boundary"
    if itype in _RESPONSES_ASSISTANT_TYPES:
        return "assistant_other"
    return "boundary"


def _count_openai_responses_turns(payload: Mapping[str, Any]) -> int:
    raw_input = payload.get("input")
    if not isinstance(raw_input, list) or not raw_input:
        return 0
    runs = 0
    in_run = False
    run_len = 0
    run_only_asst_msg = False
    for item in raw_input:
        kind = _classify_responses_item(item)
        if kind == "boundary":
            in_run = False
            run_len = 0
            run_only_asst_msg = False
            continue
        if not in_run:
            runs += 1
            in_run = True
            run_len = 1
            run_only_asst_msg = kind == "assistant_msg"
        else:
            run_len += 1
            if kind != "assistant_msg":
                run_only_asst_msg = False
    if in_run and run_len == 1 and run_only_asst_msg:
        runs -= 1
    return max(0, runs)


def count_history_model_turns(src_proto: str, payload: Mapping[str, Any] | None) -> int:
    """Count completed prior model turns in inbound conversation history without mutating payload."""
    if not isinstance(payload, Mapping):
        return 0
    proto = str(src_proto or "").strip().lower()
    if proto == "openai":
        return _count_openai_chat_turns(payload)
    if proto == "anthropic":
        return _count_anthropic_turns(payload)
    if proto in ("gemini_v1beta", "gemini"):
        return _count_gemini_turns(payload)
    if proto == "openai_responses":
        return _count_openai_responses_turns(payload)
    return 0
