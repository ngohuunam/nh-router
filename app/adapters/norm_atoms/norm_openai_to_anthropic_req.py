"""[ATOM] Chuyển đổi request OpenAI Chat Completions sang Anthropic /v1/messages + chuẩn hoá OpenAI payload.
CLI: N/A | Tool: N/A | Spec: ATOMIC-ARCHITECTURE-RULES.md §3
Tx: none | Inputs: OpenAI payload, target_model, max_output_limit -> Outputs: Anthropic or OpenAI dict
"""

from __future__ import annotations

import json
from typing import Any


def extract_text_from_content(content: Any) -> str:
    """Trích toàn bộ text từ str hoặc list block mà không cắt xén context."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for blk in content:
            if isinstance(blk, dict) and blk.get("type") in ("text", "input_text", "output_text"):
                parts.append(str(blk.get("text") or ""))
            elif isinstance(blk, str):
                parts.append(blk)
        return "\n".join(p for p in parts if p)
    return "" if content is None else str(content)


def normalize_openai_payload(
    payload: dict[str, Any],
    target_model: str,
    max_output_limit: int = 64000,
) -> dict[str, Any]:
    """Chuẩn hoá payload OpenAI (model, max_tokens vs max_completion_tokens) không cắt context."""
    out = dict(payload)
    out["model"] = target_model
    if "max_completion_tokens" in out and "max_tokens" not in out:
        out["max_tokens"] = out.pop("max_completion_tokens")
    elif "max_completion_tokens" in out and "max_tokens" in out:
        out.pop("max_completion_tokens", None)
    if "max_tokens" in out and isinstance(out["max_tokens"], int):
        out["max_tokens"] = min(out["max_tokens"], max_output_limit)
    out.pop("provider", None)
    return out


def _to_anthropic_tool_choice(choice: Any) -> dict[str, Any] | None:
    if choice is None:
        return None
    if isinstance(choice, str):
        mapped = {"auto": "auto", "none": "none", "required": "any"}.get(choice.strip().lower())
        return {"type": mapped} if mapped else None
    if isinstance(choice, dict):
        ct = choice.get("type")
        if ct in ("auto", "any", "none"):
            return {"type": ct}
        if ct == "tool":
            return {"type": "tool", "name": choice["name"]} if choice.get("name") else {"type": "any"}
        if ct == "function":
            fn = choice.get("function") or {}
            if fn.get("name"):
                return {"type": "tool", "name": fn["name"]}
    return None


def _merge_consecutive_same_role(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    for msg in messages:
        if not isinstance(msg, dict) or not msg.get("role"):
            continue
        role = msg["role"]
        if not merged or merged[-1].get("role") != role:
            merged.append(dict(msg))
            continue
        prev = merged[-1]
        pc, cc = prev.get("content"), msg.get("content")
        if isinstance(pc, list) or isinstance(cc, list):
            pb = pc if isinstance(pc, list) else [{"type": "text", "text": str(pc or "")}]
            cb = cc if isinstance(cc, list) else [{"type": "text", "text": str(cc or "")}]
            prev["content"] = pb + cb
        else:
            prev["content"] = f"{pc or ''}\n{cc or ''}".strip()
    return merged


def _convert_oai_content_to_anth(content: Any) -> Any:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return extract_text_from_content(content)
    blocks: list[dict[str, Any]] = []
    for blk in content:
        if isinstance(blk, str):
            blocks.append({"type": "text", "text": blk})
        elif isinstance(blk, dict):
            bt = blk.get("type")
            if bt in ("text", "input_text"):
                blocks.append({"type": "text", "text": str(blk.get("text") or "")})
            elif bt == "image_url":
                iu = blk.get("image_url")
                url = iu.get("url", "") if isinstance(iu, dict) else str(iu or "")
                if url.startswith("data:") and ";base64," in url:
                    meta, data = url.split(";base64,", 1)
                    blocks.append({"type": "image", "source": {"type": "base64", "media_type": meta[5:], "data": data}})
                elif url:
                    blocks.append({"type": "image", "source": {"type": "url", "url": url}})
    return blocks or ""


def openai_to_anthropic_request(
    payload: dict[str, Any],
    target_model: str,
    max_output_limit: int = 64000,
) -> dict[str, Any]:
    """Chuyển OpenAI /chat/completions request sang Anthropic /v1/messages request."""
    sys_parts: list[str] = []
    anth_msgs: list[dict[str, Any]] = []
    for msg in payload.get("messages") or []:
        if not isinstance(msg, dict):
            continue
        role = msg.get("role", "user")
        if role in ("system", "developer"):
            txt = extract_text_from_content(msg.get("content"))
            if txt:
                sys_parts.append(txt)
        elif role == "tool":
            anth_msgs.append({
                "role": "user",
                "content": [{
                    "type": "tool_result",
                    "tool_use_id": str(msg.get("tool_call_id") or "call_0"),
                    "content": extract_text_from_content(msg.get("content")),
                }],
            })
        elif role == "assistant":
            blocks: list[dict[str, Any]] = []
            txt = extract_text_from_content(msg.get("content"))
            if txt:
                blocks.append({"type": "text", "text": txt})
            for tc in msg.get("tool_calls") or []:
                fn = tc.get("function") or {}
                raw_args = fn.get("arguments") or "{}"
                try:
                    parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except Exception:
                    parsed_args = {}
                blocks.append({
                    "type": "tool_use",
                    "id": str(tc.get("id") or "call_0"),
                    "name": str(fn.get("name") or "tool"),
                    "input": parsed_args,
                })
            anth_msgs.append({"role": "assistant", "content": blocks or ""})
        else:
            anth_msgs.append({"role": "user", "content": _convert_oai_content_to_anth(msg.get("content"))})

    max_tok = int(payload.get("max_tokens") or payload.get("max_completion_tokens") or 4096)
    out: dict[str, Any] = {
        "model": target_model,
        "messages": _merge_consecutive_same_role(anth_msgs),
        "max_tokens": min(max_tok, max_output_limit),
    }
    if sys_parts:
        out["system"] = "\n\n".join(sys_parts)
    if "stream" in payload:
        out["stream"] = bool(payload["stream"])
    if "temperature" in payload:
        out["temperature"] = payload["temperature"]
    if payload.get("tools"):
        tools_out = []
        for t in payload["tools"]:
            fn = t.get("function") if isinstance(t, dict) else None
            if isinstance(fn, dict):
                tools_out.append({
                    "name": fn.get("name", "tool"),
                    "description": fn.get("description", ""),
                    "input_schema": fn.get("parameters") or {"type": "object", "properties": {}},
                })
        if tools_out:
            out["tools"] = tools_out
    tc_mapped = _to_anthropic_tool_choice(payload.get("tool_choice"))
    if tc_mapped:
        out["tool_choice"] = tc_mapped
    return out
