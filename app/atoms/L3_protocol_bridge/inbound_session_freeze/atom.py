"""[ATOM] L3_protocol_bridge/inbound_session_freeze — RC03 deep read-only payload freeze, RC01 session/turn resolution, prompt preview
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: headers, payload, client_id, request_id -> Outputs: frozen Mapping, session/turn tuples, str
"""
from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Mapping
from typing import Any, NoReturn

from protocol_bridge import InvalidProtocolPayloadError, compute_prefix_fingerprint

SESSION_HEADER_PRIORITY: tuple[str, ...] = ("x-session-id", "x-conversation-id", "x-claude-session-id")
TURN_HEADER_PRIORITY: tuple[str, ...] = ("x-turn-id", "x-claude-turn-id")
_TEXT_BLK_TYPES = frozenset({"", "text", "input_text", "output_text"})
_MEDIA_KEYS = ("image_url", "source", "inlineData", "inline_data", "fileData", "file_data")
_MAX_DEPTH = 128
_SYNTHETIC_USER_PREFIXES: tuple[str, ...] = (
    "<system-reminder>",
    "<goal_complete>",
    "Current runtime context. This snapshot supersedes",
    "Time sampled while preparing turn ",
    "[model changed: assistant turns above this point",
    "The user changed the approval policy from ",
    "This is an automatically generated checkpoint condensing an earlier ",
    "background job ",
    "Background subagent ",
)


def _is_synthetic_user_norm(norm: Any) -> bool:
    if not isinstance(norm, str):
        return False
    s = norm.strip()
    return s.startswith(_SYNTHETIC_USER_PREFIXES) or (s.startswith("Agent ") and " sent a message:" in s[:80])

def _ro_err(*_a: Any, **_kw: Any) -> NoReturn:
    raise TypeError("original_payload is read-only")

class _ReadOnlyDict(dict):  # type: ignore[type-arg]
    __setitem__ = __delitem__ = pop = popitem = update = clear = setdefault = __ior__ = _ro_err
    def __deepcopy__(self, memo: dict[int, Any]) -> dict[Any, Any]:
        out: dict[Any, Any] = {}
        memo[id(self)] = out
        for k, v in self.items():
            out[copy.deepcopy(k, memo)] = copy.deepcopy(v, memo)
        return out


class _ReadOnlyList(list):  # type: ignore[type-arg]
    __setitem__ = __delitem__ = append = extend = insert = pop = _ro_err
    remove = clear = sort = reverse = __iadd__ = __imul__ = _ro_err
    def __deepcopy__(self, memo: dict[int, Any]) -> list[Any]:
        out: list[Any] = []
        memo[id(self)] = out
        out.extend(copy.deepcopy(item, memo) for item in self)
        return out


def _clone_json_value(value: Any, _depth: int = 0) -> Any:
    if _depth > _MAX_DEPTH:
        raise InvalidProtocolPayloadError(
            f"Payload nesting depth exceeds limit ({_MAX_DEPTH})", code="payload_too_deep", http_status=400,
        )
    if isinstance(value, Mapping):
        return _ReadOnlyDict({k: _clone_json_value(v, _depth + 1) for k, v in value.items()})
    if isinstance(value, list):
        return _ReadOnlyList([_clone_json_value(item, _depth + 1) for item in value])
    if isinstance(value, tuple):
        return tuple(_clone_json_value(item, _depth + 1) for item in value)
    return copy.deepcopy(value)

def freeze_payload(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping):
        raise InvalidProtocolPayloadError("Payload must be a JSON object.", code="invalid_protocol_payload", http_status=400)
    return _clone_json_value(payload)

def _lower_headers(headers: Mapping[str, str] | None) -> dict[str, str]:
    return {str(k).lower(): str(v) for k, v in headers.items() if v is not None} if headers else {}

def _flat_blocks(val: Any) -> Any:
    if not isinstance(val, list) or not val:
        return val
    parts: list[str] = []
    for it in val:
        if isinstance(it, str):
            parts.append(it)
        elif (
            isinstance(it, Mapping)
            and str(it.get("type") or "") in _TEXT_BLK_TYPES
            and isinstance((t := it.get("text")), str)
        ):
            parts.append(t)
        else:
            return val
    return " ".join(parts) if len(parts) > 1 else parts[0]

def _fp_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    out = dict(payload)
    if isinstance((s := out.get("system")), list):
        out["system"] = _flat_blocks(s)
    if isinstance((si := out.get("systemInstruction")), Mapping) and isinstance(si.get("parts"), list):
        out["systemInstruction"] = _flat_blocks(list(si["parts"]))
    if isinstance((si2 := out.get("system_instruction")), Mapping) and isinstance(si2.get("parts"), list):
        out["system_instruction"] = _flat_blocks(list(si2["parts"]))
    for k in ("messages", "input", "contents"):
        seq = out.get(k)
        if not isinstance(seq, list):
            continue
        items: list[Any] = []
        for m in seq:
            if not isinstance(m, Mapping):
                items.append(m)
                continue
            patch: dict[str, Any] = dict(m)
            if isinstance(m.get("content"), list):
                patch["content"] = _flat_blocks(m["content"])
            if isinstance(m.get("parts"), list):
                patch["parts"] = _flat_blocks(m["parts"])
            items.append(patch)
        out[k] = items
    return out

def resolve_session_id(
    headers: Mapping[str, str] | None, payload: Mapping[str, Any], *, client_id: str,
) -> tuple[str, str, str]:
    prefix_hash = compute_prefix_fingerprint(client_id, _fp_payload(payload))
    hdrs = _lower_headers(headers)
    for hk in SESSION_HEADER_PRIORITY:
        if (val := hdrs.get(hk, "").strip()):
            return val, f"header:{hk}", prefix_hash
    for pk in ("prompt_cache_key", "safety_identifier"):
        raw = payload.get(pk)
        if isinstance(raw, str) and raw.strip():
            return raw.strip(), f"payload:{pk}", prefix_hash
    meta = payload.get("metadata")
    if isinstance(meta, Mapping):
        for mk in ("session_id", "user_id"):
            raw = meta.get(mk)
            if isinstance(raw, str) and raw.strip():
                return raw.strip(), f"payload:metadata.{mk}", prefix_hash
    return prefix_hash, "prefix_fingerprint", prefix_hash

def _strip_volatile(val: Any, _depth: int = 0) -> Any:
    if _depth > _MAX_DEPTH:
        raise InvalidProtocolPayloadError(
            f"Payload nesting depth exceeds limit ({_MAX_DEPTH})", code="payload_too_deep", http_status=400,
        )
    if isinstance(val, Mapping):
        return {k: _strip_volatile(v, _depth + 1) for k, v in val.items() if k != "cache_control"}
    return [_strip_volatile(x, _depth + 1) for x in val] if isinstance(val, list) else val


def _is_plain_text_block(item: Any) -> str | None:
    if isinstance(item, str):
        return item
    if (
        isinstance(item, Mapping)
        and str(item.get("type") or "") in _TEXT_BLK_TYPES
        and isinstance((t := item.get("text")), str)
        and not any(k in item for k in _MEDIA_KEYS)
    ):
        return t
    return None

def _norm_turn_content(val: Any) -> Any:
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, list):
        normed: list[Any] = []
        all_text = True
        for item in val:
            if (txt := _is_plain_text_block(item)) is not None:
                if (s := txt.strip()):
                    normed.append(s)
            else:
                all_text = False
                normed.append(_strip_volatile(item))
        if all_text:
            if len(normed) > 1:
                real_parts = [p for p in normed if not _is_synthetic_user_norm(p)]
                normed = real_parts or normed
            return " ".join(normed) if len(normed) > 1 else (normed[0] if normed else "")
        return normed
    return _strip_volatile(val) if isinstance(val, Mapping) else val

def _has_tool_result(content: Any) -> bool:
    return isinstance(content, list) and any(isinstance(b, Mapping) and b.get("type") == "tool_result" for b in content)

def _extract_user_turns(payload: Mapping[str, Any]) -> list[Any]:
    turns: list[Any] = []
    if isinstance((msgs := payload.get("messages")), list):
        for m in msgs:
            if isinstance(m, Mapping) and m.get("role") == "user" and not _has_tool_result(m.get("content")):
                if (norm := _norm_turn_content(m.get("content"))):
                    turns.append(norm)
    elif isinstance((inp := payload.get("input")), str):
        if (s := inp.strip()):
            turns.append(s)
    elif isinstance(inp, list):
        for it in inp:
            if isinstance(it, str):
                if (s := it.strip()):
                    turns.append(s)
            elif isinstance(it, Mapping) and it.get("type") in (None, "", "message") and it.get("role") == "user":
                if not _has_tool_result(it.get("content")) and (norm := _norm_turn_content(it.get("content"))):
                    turns.append(norm)
    elif isinstance((contents := payload.get("contents")), list):
        for c in contents:
            if isinstance(c, Mapping) and c.get("role") in (None, "", "user"):
                parts = c.get("parts")
                is_fr = isinstance(parts, list) and any(
                    isinstance(p, Mapping) and ("functionResponse" in p or "function_response" in p) for p in parts
                )
                if not is_fr and (norm := _norm_turn_content(parts)):
                    turns.append(norm)
    real_turns = [t for t in turns if not _is_synthetic_user_norm(t)]
    return real_turns or turns

def _derive_user_turn_id(payload: Mapping[str, Any]) -> str | None:
    turns = _extract_user_turns(payload)
    if not turns:
        return None
    raw = json.dumps(turns[-1], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"turn_{len(turns)}_{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:8]}"

def resolve_turn_id(headers: Mapping[str, str] | None, payload: Mapping[str, Any], *, request_id: str) -> tuple[str, str]:
    hdrs = _lower_headers(headers)
    for hk in TURN_HEADER_PRIORITY:
        if (val := hdrs.get(hk, "").strip()):
            return val, f"header:{hk}"
    meta = payload.get("metadata")
    if isinstance(meta, Mapping):
        raw = meta.get("turn_id")
        if isinstance(raw, str) and raw.strip():
            return raw.strip(), "payload:metadata.turn_id"
    if (derived := _derive_user_turn_id(payload)) is not None:
        return derived, "payload:user_turn"
    return f"single_{request_id}", "fallback"

def extract_user_prompt_preview(payload: Mapping[str, Any], *, max_chars: int = 500) -> str:
    # Adaptive Zero-Content policy (v0.4.0 G01): never persist user prompts to logs.
    del payload, max_chars
    return ""
