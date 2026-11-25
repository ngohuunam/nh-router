"""[ATOM] L2_domain/request_classifier — Pure multimodal request classification and token estimation
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: endpoint_path: str, payload: Mapping[str, Any] | None -> Outputs: RequestProfile
"""
from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

RequestType = Literal["TEXT_TOOL", "VISION", "IMAGE", "VIDEO"]
REQUEST_TYPES: tuple[RequestType, ...] = ("TEXT_TOOL", "VISION", "IMAGE", "VIDEO")
IMAGE_TOKEN_ESTIMATE: int = 256

_IMAGE_CONTAINERS = ("messages", "input", "contents", "system", "systemInstruction", "system_instruction")
_TEXT_CONTAINERS = (
    "system", "systemInstruction", "system_instruction", "instructions", "messages", "input", "contents", "prompt",
)
_GEMINI_MEDIA_KEYS = ("inlineData", "inline_data", "fileData", "file_data")
_OPAQUE_SKIP_KEYS = frozenset({"encrypted_content", "thoughtSignature", "thought_signature"})


@dataclass(frozen=True, slots=True)
class RequestProfile:
    request_type: RequestType
    required_capabilities: frozenset[str]
    estimated_context_tokens: int
    requested_max_output: int | None
    has_tool: bool


def _coerce_payload(payload: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if payload is None:
        return {}
    if not isinstance(payload, Mapping):
        raise TypeError(f"payload must be a Mapping or None, got {type(payload).__name__}")
    return payload


def _is_gemini_image_media(sub: Mapping[str, Any]) -> bool:
    mime = str(sub.get("mimeType") or sub.get("mime_type") or "").strip().lower()
    if mime:
        return mime.startswith("image/")
    return bool(sub.get("data") or sub.get("fileUri") or sub.get("file_uri"))


def _node_is_image(node: Mapping[str, Any]) -> bool:
    btype = node.get("type")
    if btype == "document":
        return False
    if btype in ("image_url", "input_image"):
        return True
    if btype == "image":
        src = node.get("source")
        if isinstance(src, Mapping):
            return src.get("type") in ("base64", "url", "file", None) or "data" in src or "url" in src or "file_id" in src
        return True
    if btype is None and isinstance(node.get("image_url"), (str, Mapping)) and bool(node["image_url"]):
        return True
    return any(isinstance(sub := node.get(gk), Mapping) and _is_gemini_image_media(sub) for gk in _GEMINI_MEDIA_KEYS)


def payload_contains_image(payload: Mapping[str, Any] | None) -> bool:
    p = _coerce_payload(payload)
    stack: list[Any] = [p.get(k) for k in _IMAGE_CONTAINERS if k in p]
    seen: set[int] = set()
    while stack:
        cur = stack.pop()
        if isinstance(cur, Mapping):
            cid = id(cur)
            if cid in seen:
                continue
            seen.add(cid)
            if _node_is_image(cur):
                return True
            skip_keys = {"source"} if cur.get("type") == "document" else ({"input"} if cur.get("type") == "tool_use" else set())
            skip_keys |= {"functionCall", "function_call"}
            for k, v in cur.items():
                if k not in skip_keys and isinstance(v, (Mapping, list, tuple)):
                    stack.append(v)
        elif isinstance(cur, (list, tuple)):
            cid = id(cur)
            if cid in seen:
                continue
            seen.add(cid)
            for item in cur:
                if isinstance(item, (Mapping, list, tuple)):
                    stack.append(item)
    return False


def payload_has_tools(payload: Mapping[str, Any] | None) -> bool:
    p = _coerce_payload(payload)
    raw_tools = p.get("tools")
    if isinstance(raw_tools, list):
        for item in raw_tools:
            if not isinstance(item, Mapping) or not item:
                continue
            if "functionDeclarations" in item or "function_declarations" in item:
                fd_camel = item.get("functionDeclarations")
                fd_snake = item.get("function_declarations")
                extra_keys = set(item.keys()) - {"functionDeclarations", "function_declarations"}
                has_camel = isinstance(fd_camel, list) and len(fd_camel) > 0
                has_snake = isinstance(fd_snake, list) and len(fd_snake) > 0
                if has_camel or has_snake or extra_keys:
                    return True
            else:
                return True
    raw_funcs = p.get("functions")
    if isinstance(raw_funcs, list) and any(isinstance(f, Mapping) and len(f) > 0 for f in raw_funcs):
        return True
    return False


def _parse_nonneg_int(val: Any) -> int | None:
    if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
        return int(val)
    return None


def extract_requested_max_output(payload: Mapping[str, Any] | None) -> int | None:
    p = _coerce_payload(payload)
    for key in ("max_output_tokens", "max_completion_tokens", "max_tokens"):
        if (parsed := _parse_nonneg_int(p.get(key))) is not None:
            return parsed
    for cfg_key, tok_key in (("generationConfig", "maxOutputTokens"), ("generation_config", "max_output_tokens")):
        cfg = p.get(cfg_key)
        if isinstance(cfg, Mapping):
            alt_key = "max_output_tokens" if tok_key == "maxOutputTokens" else "maxOutputTokens"
            for k in (tok_key, alt_key):
                if (parsed := _parse_nonneg_int(cfg.get(k))) is not None:
                    return parsed
    return None


def _is_base64_media_uri(val: str) -> bool:
    return val.startswith("data:") and ";base64," in val[:80]


def estimate_tokens(payload: Mapping[str, Any] | None) -> int:
    p = _coerce_payload(payload)
    char_count = 0
    media_tokens = 0
    for tk in ("tools", "functions"):
        tv = p.get(tk)
        if isinstance(tv, Sequence) and not isinstance(tv, (str, bytes)) and len(tv) > 0:
            char_count += len(json.dumps(tv, ensure_ascii=False, separators=(",", ":")))
    stack: list[Any] = [p[k] for k in _TEXT_CONTAINERS if k in p]
    seen: set[int] = set()
    while stack:
        cur = stack.pop()
        if isinstance(cur, str):
            if _is_base64_media_uri(cur):
                media_tokens += IMAGE_TOKEN_ESTIMATE
            else:
                char_count += len(cur)
        elif isinstance(cur, Mapping):
            cid = id(cur)
            if cid in seen:
                continue
            seen.add(cid)
            btype = cur.get("type")
            if btype in ("image_url", "input_image", "image"):
                media_tokens += IMAGE_TOKEN_ESTIMATE
                for k, v in cur.items():
                    if k not in ("image_url", "source", "data", "url", "b64_json") and isinstance(v, str):
                        char_count += len(v)
                continue
            if btype == "document" and isinstance(cur.get("source"), Mapping) and cur["source"].get("type") == "base64":
                media_tokens += IMAGE_TOKEN_ESTIMATE
                for k, v in cur.items():
                    if k != "source":
                        stack.append(v)
                continue
            for k, v in cur.items():
                if k in _OPAQUE_SKIP_KEYS:
                    continue
                if k in _GEMINI_MEDIA_KEYS and isinstance(v, Mapping):
                    media_tokens += IMAGE_TOKEN_ESTIMATE
                    continue
                if k == "image_url" and isinstance(v, (str, Mapping)):
                    media_tokens += IMAGE_TOKEN_ESTIMATE
                    continue
                if isinstance(v, (str, Mapping, list, tuple)):
                    stack.append(v)
        elif isinstance(cur, (list, tuple)):
            cid = id(cur)
            if cid in seen:
                continue
            seen.add(cid)
            stack.extend(cur)
    return media_tokens + (math.ceil(char_count / 4) if char_count > 0 else 0)


def profile_for_request_type(
    request_type: str, *, has_tool: bool = False,
    estimated_context_tokens: int = 0, requested_max_output: int | None = None,
) -> RequestProfile:
    rt = str(request_type or "").strip().upper()
    if rt not in REQUEST_TYPES:
        raise ValueError(f"Unsupported request_type: {request_type!r}")
    if rt == "IMAGE":
        return RequestProfile("IMAGE", frozenset({"IMAGE"}), 0, None, False)
    if rt == "VIDEO":
        return RequestProfile("VIDEO", frozenset({"VIDEO"}), 0, None, False)
    typed_rt: RequestType = "VISION" if rt == "VISION" else "TEXT_TOOL"
    base_cap = "VISION" if typed_rt == "VISION" else "TEXT"
    caps = frozenset({base_cap, "TOOL"} if has_tool else {base_cap})
    return RequestProfile(typed_rt, caps, int(estimated_context_tokens), requested_max_output, bool(has_tool))


def classify_request(endpoint_path: str, payload: Mapping[str, Any] | None = None) -> RequestProfile:
    path = str(endpoint_path or "").strip().split("?", 1)[0].lower()
    if "/images/generations" in path:
        return RequestProfile("IMAGE", frozenset({"IMAGE"}), 0, None, False)
    if "/videos/generations" in path:
        return RequestProfile("VIDEO", frozenset({"VIDEO"}), 0, None, False)
    p = _coerce_payload(payload)
    has_img = payload_contains_image(p)
    has_tool = payload_has_tools(p)
    req_type: RequestType = "VISION" if has_img else "TEXT_TOOL"
    base_cap = "VISION" if has_img else "TEXT"
    caps = frozenset({base_cap, "TOOL"} if has_tool else {base_cap})
    return RequestProfile(req_type, caps, estimate_tokens(p), extract_requested_max_output(p), has_tool)
