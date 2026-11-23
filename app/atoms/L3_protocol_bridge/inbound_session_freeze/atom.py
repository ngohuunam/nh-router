"""[ATOM] L3_protocol_bridge/inbound_session_freeze — RC03 deep read-only payload freeze, RC01 session/turn resolution, prompt preview
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: headers, payload, client_id, request_id -> Outputs: frozen Mapping, session/turn tuples, str
"""
from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any, NoReturn

from protocol_bridge import InvalidProtocolPayloadError, compute_prefix_fingerprint

SESSION_HEADER_PRIORITY: tuple[str, ...] = ("x-session-id", "x-conversation-id", "x-claude-session-id")
TURN_HEADER_PRIORITY: tuple[str, ...] = ("x-turn-id", "x-claude-turn-id")
_TEXT_BLK_TYPES = frozenset({"", "text", "input_text", "output_text"})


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
    __setitem__ = _ro_err
    __delitem__ = _ro_err
    append = _ro_err
    extend = _ro_err
    insert = _ro_err
    pop = _ro_err
    remove = _ro_err
    clear = _ro_err
    sort = _ro_err
    reverse = _ro_err
    __iadd__ = _ro_err
    __imul__ = _ro_err

    def __deepcopy__(self, memo: dict[int, Any]) -> list[Any]:
        out: list[Any] = []
        memo[id(self)] = out
        out.extend(copy.deepcopy(item, memo) for item in self)
        return out


def _clone_json_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return _ReadOnlyDict({k: _clone_json_value(v) for k, v in value.items()})
    if isinstance(value, list):
        return _ReadOnlyList([_clone_json_value(item) for item in value])
    if isinstance(value, tuple):
        return tuple(_clone_json_value(item) for item in value)
    return copy.deepcopy(value)


def freeze_payload(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping):
        raise InvalidProtocolPayloadError(
            "Payload must be a JSON object.",
            code="invalid_protocol_payload",
            http_status=400,
        )
    return _clone_json_value(payload)


def _lower_headers(headers: Mapping[str, str] | None) -> dict[str, str]:
    if not headers:
        return {}
    return {str(k).lower(): str(v) for k, v in headers.items() if v is not None}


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
    headers: Mapping[str, str] | None,
    payload: Mapping[str, Any],
    *,
    client_id: str,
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


def resolve_turn_id(
    headers: Mapping[str, str] | None,
    payload: Mapping[str, Any],
    *,
    request_id: str,
) -> tuple[str, str]:
    hdrs = _lower_headers(headers)
    for hk in TURN_HEADER_PRIORITY:
        if (val := hdrs.get(hk, "").strip()):
            return val, f"header:{hk}"
    meta = payload.get("metadata")
    if isinstance(meta, Mapping):
        raw = meta.get("turn_id")
        if isinstance(raw, str) and raw.strip():
            return raw.strip(), "payload:metadata.turn_id"
    return f"single_{request_id}", "fallback"


def _text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, Mapping):
                if isinstance((txt := item.get("text")), str):
                    parts.append(txt)
                elif isinstance((val := item.get("content")), str):
                    parts.append(val)
        return " ".join(parts)
    return ""


def extract_user_prompt_preview(payload: Mapping[str, Any], *, max_chars: int = 500) -> str:
    raw = ""
    if isinstance((msgs := payload.get("messages")), list) and msgs:
        chosen = next((m for m in reversed(msgs) if isinstance(m, Mapping) and m.get("role") == "user"), msgs[-1])
        if isinstance(chosen, Mapping):
            raw = _text_from_content(chosen.get("content"))
    elif isinstance((inp := payload.get("input")), str):
        raw = inp
    elif isinstance(inp, list) and inp:
        chosen = next((m for m in reversed(inp) if isinstance(m, Mapping) and m.get("role") == "user"), inp[-1])
        if isinstance(chosen, Mapping):
            raw = _text_from_content(chosen.get("content")) or (
                str(chosen.get("text")) if isinstance(chosen.get("text"), str) else ""
            )
    elif isinstance((contents := payload.get("contents")), list) and contents:
        chosen = next(
            (c for c in reversed(contents) if isinstance(c, Mapping) and c.get("role") in ("user", None, "")),
            contents[-1],
        )
        if isinstance(chosen, Mapping) and isinstance((parts := chosen.get("parts")), list):
            raw = " ".join(str(p.get("text")) for p in parts if isinstance(p, Mapping) and isinstance(p.get("text"), str))
    elif isinstance((prompt := payload.get("prompt")), str):
        raw = prompt
    return " ".join(raw.split())[: max(0, max_chars)]
