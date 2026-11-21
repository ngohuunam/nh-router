"""[ATOM] Chuyển đổi request & non-stream response cho OpenAI Responses API (/v1/responses).
CLI: N/A | Tool: N/A | Spec: ATOMIC-ARCHITECTURE-RULES.md §3
Tx: none | Inputs: OpenAI/Anthropic payload or Responses JSON -> Outputs: normalized dict
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

from app.adapters.norm_atoms.norm_anthropic_to_openai_req import anthropic_to_openai_request
from app.adapters.norm_atoms.norm_openai_to_anthropic_req import extract_text_from_content


def _to_responses_parts(role: str, content: Any) -> Any:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return extract_text_from_content(content)
    t_type = "output_text" if role == "assistant" else "input_text"
    parts: list[dict[str, Any]] = []
    for blk in content:
        if isinstance(blk, str) and blk:
            parts.append({"type": t_type, "text": blk})
        elif isinstance(blk, dict):
            bt = blk.get("type")
            if bt in ("text", "input_text", "output_text") and blk.get("text"):
                parts.append({"type": t_type, "text": str(blk["text"])})
            elif bt == "image_url" and role != "assistant":
                iu = blk.get("image_url")
                url = iu.get("url", "") if isinstance(iu, dict) else str(iu or "")
                if url:
                    parts.append({"type": "input_image", "image_url": url})
            elif bt == "input_image":
                parts.append(dict(blk))
    if not parts:
        return ""
    if len(parts) == 1 and parts[0].get("type") in ("input_text", "output_text"):
        return parts[0]["text"]
    return parts


def _flatten_tools(tools: Any) -> list[dict[str, Any]]:
    if not isinstance(tools, list):
        return []
    out: list[dict[str, Any]] = []
    for t in tools:
        if not isinstance(t, dict):
            continue
        fn = t.get("function") if isinstance(t.get("function"), dict) else t
        name = fn.get("name")
        if not name:
            continue
        out.append({
            "type": "function",
            "name": str(name),
            "description": str(fn.get("description") or ""),
            "parameters": fn.get("parameters") or fn.get("input_schema") or {"type": "object", "properties": {}},
        })
    return out


def openai_to_responses_request(
    payload: dict[str, Any],
    target_model: str,
    max_output_limit: int = 64000,
) -> dict[str, Any]:
    """Chuyển OpenAI /chat/completions request sang OpenAI /v1/responses request."""
    instructions: list[str] = []
    items: list[dict[str, Any]] = []
    for msg in payload.get("messages") or []:
        if not isinstance(msg, dict):
            continue
        role = msg.get("role", "user")
        if role in ("system", "developer"):
            txt = extract_text_from_content(msg.get("content"))
            if txt:
                instructions.append(txt)
        elif role == "tool":
            items.append({
                "type": "function_call_output",
                "call_id": str(msg.get("tool_call_id") or "call_0"),
                "output": extract_text_from_content(msg.get("content")),
            })
        elif role == "assistant":
            txt = extract_text_from_content(msg.get("content"))
            if txt:
                items.append({"role": "assistant", "content": txt})
            for tc in msg.get("tool_calls") or []:
                fn = tc.get("function") or {}
                items.append({
                    "type": "function_call",
                    "call_id": str(tc.get("id") or "call_0"),
                    "name": str(fn.get("name") or "tool"),
                    "arguments": str(fn.get("arguments") or "{}"),
                })
        else:
            items.append({"role": "user", "content": _to_responses_parts("user", msg.get("content"))})

    max_out = int(payload.get("max_output_tokens") or payload.get("max_tokens") or payload.get("max_completion_tokens") or 4096)
    out: dict[str, Any] = {
        "model": target_model,
        "input": items,
        "max_output_tokens": min(max_out, max_output_limit),
    }
    if instructions:
        out["instructions"] = "\n\n".join(instructions)
    if "stream" in payload:
        out["stream"] = bool(payload["stream"])
    if payload.get("tools"):
        out["tools"] = _flatten_tools(payload["tools"])
    return out


def anthropic_to_responses_request(
    payload: dict[str, Any],
    target_model: str,
    max_output_limit: int = 64000,
) -> dict[str, Any]:
    """Chuyển Anthropic /v1/messages request sang OpenAI /v1/responses request."""
    oai = anthropic_to_openai_request(payload, target_model, max_output_limit)
    return openai_to_responses_request(oai, target_model, max_output_limit)


def responses_to_openai_response(resp: dict[str, Any], model_id: str) -> dict[str, Any]:
    """Chuyển non-stream /v1/responses JSON sang OpenAI chat.completion JSON."""
    texts: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    for item in resp.get("output") or []:
        if not isinstance(item, dict):
            continue
        it = item.get("type")
        if it == "message":
            for blk in item.get("content") or []:
                if isinstance(blk, dict) and blk.get("type") in ("output_text", "text"):
                    texts.append(str(blk.get("text") or ""))
        elif it == "function_call":
            tool_calls.append({
                "id": str(item.get("call_id") or item.get("id") or f"call_{uuid.uuid4().hex[:10]}"),
                "type": "function",
                "function": {"name": str(item.get("name") or "tool"), "arguments": str(item.get("arguments") or "{}")},
            })
    if not texts and resp.get("output_text"):
        texts.append(str(resp["output_text"]))
    msg: dict[str, Any] = {"role": "assistant", "content": "\n".join(texts)}
    if tool_calls:
        msg["tool_calls"] = tool_calls
    u = resp.get("usage") or {}
    in_tok = int(u.get("input_tokens") or 0)
    out_tok = int(u.get("output_tokens") or 0)
    cached = int((u.get("input_tokens_details") or {}).get("cached_tokens") or 0)
    return {
        "id": str(resp.get("id") or f"chatcmpl-{uuid.uuid4().hex[:16]}"),
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model_id,
        "choices": [{"index": 0, "message": msg, "finish_reason": "tool_calls" if tool_calls else "stop"}],
        "usage": {
            "prompt_tokens": in_tok,
            "completion_tokens": out_tok,
            "total_tokens": in_tok + out_tok,
            "prompt_tokens_details": {"cached_tokens": cached},
        },
    }
