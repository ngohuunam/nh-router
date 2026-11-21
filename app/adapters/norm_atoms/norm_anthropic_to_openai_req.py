"""[ATOM] Chuyển đổi request Anthropic /v1/messages sang OpenAI /chat/completions request.
CLI: N/A | Tool: N/A | Spec: ATOMIC-ARCHITECTURE-RULES.md §3
Tx: none | Inputs: Anthropic payload, target_model, max_output_limit -> Outputs: OpenAI dict
"""

from __future__ import annotations

import json
from typing import Any

from app.adapters.norm_atoms.norm_openai_to_anthropic_req import extract_text_from_content


def _anth_system_to_text(system: Any) -> str:
    if isinstance(system, str):
        return system
    if isinstance(system, list):
        parts = [str(b.get("text", "")) if isinstance(b, dict) else str(b) for b in system]
        return "\n\n".join(p for p in parts if p)
    return ""


def _anth_image_to_openai(block: dict[str, Any]) -> dict[str, Any] | None:
    src = block.get("source") or {}
    if src.get("type") == "base64" and src.get("data"):
        mt = src.get("media_type", "image/png")
        return {"type": "image_url", "image_url": {"url": f"data:{mt};base64,{src['data']}"}}
    if src.get("type") == "url" and src.get("url"):
        return {"type": "image_url", "image_url": {"url": src["url"]}}
    return None


def anthropic_to_openai_request(
    payload: dict[str, Any],
    target_model: str,
    max_output_limit: int = 64000,
) -> dict[str, Any]:
    """Chuyển Anthropic /v1/messages request sang OpenAI /chat/completions request."""
    openai_msgs: list[dict[str, Any]] = []
    sys_txt = _anth_system_to_text(payload.get("system"))
    if sys_txt:
        openai_msgs.append({"role": "system", "content": sys_txt})

    for msg in payload.get("messages") or []:
        if not isinstance(msg, dict):
            continue
        role = msg.get("role", "user")
        if role in ("system", "developer"):
            txt = extract_text_from_content(msg.get("content"))
            if txt:
                openai_msgs.insert(0, {"role": "system", "content": txt})
            continue
        content = msg.get("content")
        if role == "assistant":
            text_parts: list[str] = []
            tool_calls: list[dict[str, Any]] = []
            if isinstance(content, str):
                text_parts.append(content)
            elif isinstance(content, list):
                for blk in content:
                    if not isinstance(blk, dict):
                        continue
                    bt = blk.get("type")
                    if bt == "text":
                        text_parts.append(str(blk.get("text") or ""))
                    elif bt == "tool_use":
                        tool_calls.append({
                            "id": str(blk.get("id") or "call_0"),
                            "type": "function",
                            "function": {
                                "name": str(blk.get("name") or "tool"),
                                "arguments": json.dumps(blk.get("input") or {}, ensure_ascii=False),
                            },
                        })
            amsg: dict[str, Any] = {"role": "assistant", "content": "\n".join(text_parts)}
            if tool_calls:
                amsg["tool_calls"] = tool_calls
            openai_msgs.append(amsg)
        else:
            if isinstance(content, str):
                openai_msgs.append({"role": "user", "content": content})
            elif isinstance(content, list):
                user_parts: list[dict[str, Any]] = []
                for blk in content:
                    if not isinstance(blk, dict):
                        continue
                    bt = blk.get("type")
                    if bt == "tool_result":
                        if user_parts:
                            openai_msgs.append({"role": "user", "content": user_parts})
                            user_parts = []
                        openai_msgs.append({
                            "role": "tool",
                            "tool_call_id": str(blk.get("tool_use_id") or "call_0"),
                            "content": extract_text_from_content(blk.get("content")),
                        })
                    elif bt == "text":
                        user_parts.append({"type": "text", "text": str(blk.get("text") or "")})
                    elif bt == "image":
                        img = _anth_image_to_openai(blk)
                        if img:
                            user_parts.append(img)
                if user_parts:
                    openai_msgs.append({"role": "user", "content": user_parts})

    out: dict[str, Any] = {
        "model": target_model,
        "messages": openai_msgs,
        "max_tokens": min(int(payload.get("max_tokens") or 4096), max_output_limit),
    }
    if "stream" in payload:
        out["stream"] = bool(payload["stream"])
    if "temperature" in payload:
        out["temperature"] = payload["temperature"]
    if payload.get("tools"):
        out["tools"] = [
            {
                "type": "function",
                "function": {
                    "name": t.get("name", "tool"),
                    "description": t.get("description", ""),
                    "parameters": t.get("input_schema") or {"type": "object", "properties": {}},
                },
            }
            for t in payload["tools"]
            if isinstance(t, dict)
        ]
    tc = payload.get("tool_choice")
    if isinstance(tc, dict):
        ct = tc.get("type")
        if ct == "auto":
            out["tool_choice"] = "auto"
        elif ct == "any":
            out["tool_choice"] = "required"
        elif ct == "none":
            out["tool_choice"] = "none"
        elif ct == "tool" and tc.get("name"):
            out["tool_choice"] = {"type": "function", "function": {"name": tc["name"]}}
    return out
