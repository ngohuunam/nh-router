"""[ATOM] L3_protocol_bridge/gemini_replay_cache — In-memory TTL LRU replay cache and thoughtSignature invariant guard
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: signature str, CloudCode raw body, model str -> Outputs: validated base64 sig, sanitized bytes, split effort
"""
from __future__ import annotations

import base64
import binascii
import gzip
import json
import math
import threading
import time
from collections import OrderedDict
from collections.abc import Mapping
from typing import Any

PLACEHOLDER_THOUGHT_SIGNATURE = "c2tpcF90aG91Z2h0X3NpZ25hdHVyZV92YWxpZGF0b3I="
_RAW_PLACEHOLDER = "skip_thought_signature_validator"
_SYNTHETIC_PREFIXES = ("agy-openai-reasoning-v1:", "agy-anthropic-sig-v1:", "agy-raw-sig-v1:")
_VALID_EFFORTS = frozenset({"minimal", "low", "medium", "high", "xhigh"})
_MAX_SANITIZE_BYTES = 32 << 20


def split_model_effort(model: str) -> tuple[str, str]:
    raw = str(model or "").strip()
    if "@" not in raw:
        return raw, ""
    head, tail = raw.rsplit("@", 1)
    effort = tail.strip().lower()
    if head.strip() and effort in _VALID_EFFORTS:
        return head.strip(), effort
    return raw, ""


def is_placeholder_thought_signature(sig: str | None) -> bool:
    s = str(sig or "").strip()
    return s in ("", PLACEHOLDER_THOUGHT_SIGNATURE, _RAW_PLACEHOLDER)


def is_byom_synthetic_thought_signature(sig: str | None) -> bool:
    s = str(sig or "").strip()
    if not s:
        return False
    try:
        decoded = base64.b64decode(s, validate=True).decode("utf-8", errors="ignore")
    except (binascii.Error, ValueError):
        return False
    return decoded.startswith(_SYNTHETIC_PREFIXES)


def ensure_gemini_wire_thought_signature(sig: str | None) -> str:
    s = str(sig or "").strip()
    if not s or s == _RAW_PLACEHOLDER or is_byom_synthetic_thought_signature(s):
        return PLACEHOLDER_THOUGHT_SIGNATURE
    try:
        base64.b64decode(s, validate=True)
        return s
    except (binascii.Error, ValueError):
        return PLACEHOLDER_THOUGHT_SIGNATURE


def _sanitize_node(value: Any) -> bool:
    modified = False
    if isinstance(value, dict):
        for child in value.values():
            if _sanitize_node(child):
                modified = True
        for key in ("thoughtSignature", "thought_signature"):
            sig = value.get(key)
            if isinstance(sig, str) and is_byom_synthetic_thought_signature(sig):
                if "functionCall" in value or "function_call" in value:
                    value[key] = PLACEHOLDER_THOUGHT_SIGNATURE
                else:
                    value.pop(key, None)
                modified = True
    elif isinstance(value, list):
        for child in value:
            if _sanitize_node(child):
                modified = True
    return modified


def sanitize_cloudcode_request_body(raw: bytes, content_encoding: str = "") -> tuple[bytes, bool, bool]:
    is_gzip = content_encoding.strip().lower() == "gzip"
    if not is_gzip and b"thoughtSignature" not in raw and b"thought_signature" not in raw:
        return raw, False, False
    decoded = raw
    if is_gzip:
        try:
            decoded = gzip.decompress(raw)
        except Exception:
            return raw, False, False
        if len(decoded) > _MAX_SANITIZE_BYTES:
            return raw, False, False
    try:
        doc = json.loads(decoded.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return raw, False, False
    if not _sanitize_node(doc):
        return raw, False, False
    try:
        out = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError):
        return raw, False, False
    return out, is_gzip, True


class GeminiReplayCache:
    """Thread-safe bounded in-memory LRU cache for provider replay data (zero disk persistence)."""

    def __init__(self, max_entries: int = 4096, max_bytes: int = 32 << 20, ttl_s: float = 86400.0) -> None:
        self._lock = threading.Lock()
        self._entries: OrderedDict[str, tuple[bytes, float, int]] = OrderedDict()
        self._max_entries = max(1, int(max_entries))
        self._max_bytes = max(1024, int(max_bytes))
        self._ttl_s = max(1.0, float(ttl_s))
        self._total_bytes = 0

    def _prune_expired(self, now: float) -> None:
        dead = [k for k, (_, exp, _) in self._entries.items() if now >= exp]
        for k in dead:
            _, _, sz = self._entries.pop(k)
            self._total_bytes -= sz

    def put(self, key: str, data: bytes, *, now: float | None = None) -> None:
        if not key:
            return
        payload = bytes(data)
        sz = len(key.encode("utf-8")) + len(payload)
        if sz > self._max_bytes:
            return
        ts = time.monotonic() if now is None else float(now)
        with self._lock:
            self._prune_expired(ts)
            if key in self._entries:
                _, _, old_sz = self._entries.pop(key)
                self._total_bytes -= old_sz
            self._entries[key] = (payload, ts + self._ttl_s, sz)
            self._total_bytes += sz
            while len(self._entries) > self._max_entries or self._total_bytes > self._max_bytes:
                _, (_, _, ev_sz) = self._entries.popitem(last=False)
                self._total_bytes -= ev_sz

    def get(self, key: str, *, now: float | None = None) -> bytes | None:
        if not key:
            return None
        ts = time.monotonic() if now is None else float(now)
        with self._lock:
            self._prune_expired(ts)
            item = self._entries.get(key)
            if item is None:
                return None
            self._entries.move_to_end(key)
            return bytes(item[0])

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._total_bytes = 0

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)


_DEFAULT_REPLAY_CACHE = GeminiReplayCache()


def get_default_replay_cache() -> GeminiReplayCache:
    return _DEFAULT_REPLAY_CACHE


def estimate_gemini_count_tokens(payload: Mapping[str, Any]) -> int:
    chars, media_tokens = 0, 0
    for sys_k in ("systemInstruction", "system_instruction"):
        if isinstance((sys_obj := payload.get(sys_k)), Mapping):
            for p in (sys_obj.get("parts") or ()):
                if isinstance(p, Mapping) and isinstance(p.get("text"), str):
                    chars += len(p["text"])
    for c in (payload.get("contents") or ()):
        if not isinstance(c, Mapping):
            continue
        for p in (c.get("parts") or ()):
            if not isinstance(p, Mapping):
                continue
            if isinstance(p.get("text"), str):
                chars += len(p["text"])
            if "inlineData" in p or "inline_data" in p or "fileData" in p or "file_data" in p:
                media_tokens += 258
            for fk in ("functionCall", "function_call", "functionResponse", "function_response"):
                if isinstance(p.get(fk), Mapping):
                    chars += len(json.dumps(p[fk], ensure_ascii=False))
    if isinstance((tools := payload.get("tools")), list):
        chars += len(json.dumps(tools, ensure_ascii=False))
    return max(1, math.ceil(chars / 4.0) + media_tokens)
