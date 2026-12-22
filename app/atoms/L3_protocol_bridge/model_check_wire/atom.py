"""[ATOM] L3_protocol_bridge/model_check_wire — Build and parse bounded model-check wire payloads
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: protocol/model/wire body -> Outputs: payload/text
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

MODEL_CHECK_PROMPT = "Reply with the single word: OK"
MODEL_CHECK_INSTRUCTIONS = "You are ZCode, an interactive agent."


def build_model_check_payload(
    proto: str, model: str, prompt: str = MODEL_CHECK_PROMPT,
    instructions: str = MODEL_CHECK_INSTRUCTIONS,
) -> dict[str, Any]:
    if proto == "openai":
        messages = [{"role": "system", "content": instructions}, {"role": "user", "content": prompt}]
        return {"model": model, "messages": messages, "max_tokens": 16, "stream": False}
    if proto == "openai_responses":
        return {"model": model, "instructions": instructions, "input": prompt,
                "max_output_tokens": 16, "stream": False}
    if proto == "anthropic":
        return {"model": model, "max_tokens": 16, "system": instructions,
                "messages": [{"role": "user", "content": prompt}]}
    if proto == "gemini_v1beta":
        return {"systemInstruction": {"parts": [{"text": instructions}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"maxOutputTokens": 16}}
    raise ValueError(f"Protocol {proto!r} không hỗ trợ kiểm tra model")


def _text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(item["text"] for item in content
                       if isinstance(item, Mapping) and isinstance(item.get("text"), str))
    return ""


def _responses_text(body: Mapping[str, Any]) -> str:
    direct = body.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct
    output = body.get("output")
    if isinstance(output, list):
        return "".join(_text_from_content(item.get("content")) for item in output
                       if isinstance(item, Mapping))
    return ""


def extract_model_reply(body: Any, proto: str) -> str:
    if not isinstance(body, Mapping) or body.get("error"):
        return ""
    if proto == "openai":
        choices = body.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], Mapping):
            first = choices[0]
            msg = first.get("message")
            return (_text_from_content(msg.get("content")) if isinstance(msg, Mapping) else "") or (
                first.get("text", "") if isinstance(first.get("text"), str) else "")
    if proto == "openai_responses":
        return _responses_text(body)
    if proto == "anthropic":
        content = body.get("content")
        if isinstance(content, list):
            return "".join(item.get("text", "") for item in content if isinstance(item, Mapping)
                           and isinstance(item.get("text"), str))
    if proto == "gemini_v1beta":
        candidates = body.get("candidates")
        if isinstance(candidates, list) and candidates and isinstance(candidates[0], Mapping):
            content = candidates[0].get("content")
            if isinstance(content, Mapping):
                return _text_from_content(content.get("parts"))
    return ""


def extract_model_sse_text(raw: str) -> str:
    parts: list[str] = []
    completed = ""
    terminal_error = False
    for line in raw.splitlines():
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if not data or data == "[DONE]":
            continue
        try:
            obj = json.loads(data)
        except ValueError:
            continue
        if not isinstance(obj, Mapping):
            continue
        choices = obj.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], Mapping):
            delta = choices[0].get("delta")
            if isinstance(delta, Mapping) and isinstance(delta.get("content"), str):
                parts.append(delta["content"])
        if obj.get("type") == "response.output_text.delta" and isinstance(obj.get("delta"), str):
            parts.append(obj["delta"])
        if obj.get("type") == "response.failed" or obj.get("error"):
            terminal_error = True
        response = obj.get("response")
        if isinstance(response, Mapping):
            terminal_error |= bool(response.get("error")) or response.get("status") == "failed"
            completed = _responses_text(response) or completed
    return "" if terminal_error else ("".join(parts) or completed)


def requires_stream(raw: str) -> bool:
    try:
        body = json.loads(raw)
    except ValueError:
        return False
    if not isinstance(body, Mapping) or not isinstance(body.get("error"), Mapping):
        return False
    error = body["error"]
    code = str(error.get("code") or error.get("type") or "").lower()
    message = str(error.get("message") or "").lower()
    return "stream_required" in code or ("stream" in message and ("required" in message or "must" in message))
