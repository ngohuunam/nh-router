"""[ATOM] L3_protocol_bridge/stream_precommit_shield — Pre-commit SSE buffer shield with zero-content commit telemetry
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: owner | Inputs: SSE frame bytes -> Outputs: gated bytes
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from contextlib import suppress
from typing import Any

from app.atoms.L0_foundation.log_correlation import bind_log_context, get_event_collector, get_log_context, record_context_event

DEFAULT_SHIELD_MAX_FRAMES: int = 16
DEFAULT_SHIELD_MAX_BYTES: int = 4096

EVENT_COMMIT: str = "NH_STREAM_PRECOMMIT_COMMITTED"
REASON_NON_HOLDABLE: str = "non_holdable"
REASON_FRAME_LIMIT: str = "frame_limit"
REASON_BYTE_LIMIT: str = "byte_limit"
REASON_BOTH_LIMITS: str = "frame_and_byte_limit"
REASON_EOF_FLUSH: str = "eof_flush"

_HEARTBEAT_EVENTS: frozenset[str] = frozenset({"keepalive", "heartbeat"})
_LIFECYCLE_EVENTS: frozenset[str] = _HEARTBEAT_EVENTS | frozenset({
    "response.created", "response.in_progress", "response.queued", "response.content_part.added",
    "response.output_text.done", "response.content_part.done", "response.output_item.done",
    "response.reasoning_summary_part.added", "response.reasoning_summary_part.done", "response.metadata",
    "codex.rate_limits", "codex.response.metadata", "responsesapi.websocket_timing", "message_start",
    "content_block_stop", "ping",
})
_TELEMETRY_EVENT_TYPES = _LIFECYCLE_EVENTS | frozenset({
    "response.output_item.added", "response.output_text.delta", "response.reasoning_summary_text.delta",
    "response.reasoning_text.delta", "response.function_call_arguments.delta", "response.function_call_arguments.done",
    "response.completed", "response.failed", "response.incomplete", "error", "content_block_start",
    "content_block_delta", "message_delta", "message_stop",
})
_SUSPECT_PREFIXES: tuple[str, ...] = ('{"error"', '{"code"')


def _is_suspect_or_blank(text: str, lead: str) -> bool:
    comb = (lead + text).lstrip()
    return (not comb) or any(comb.startswith(p) or p.startswith(comb) for p in _SUSPECT_PREFIXES)


def _extract_sse_events(chunk: bytes) -> list[tuple[str, str]]:
    events: list[tuple[str, str]] = []
    cur_ev, data_lines = "", []
    for raw_line in chunk.decode("utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line:
            if cur_ev or data_lines:
                events.append((cur_ev, "\n".join(data_lines)))
                cur_ev, data_lines = "", []
        elif line.startswith("event:"):
            if data_lines:
                events.append((cur_ev, "\n".join(data_lines)))
                data_lines = []
            cur_ev = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    if cur_ev or data_lines:
        events.append((cur_ev, "\n".join(data_lines)))
    return events


def _check_texts(vals: list[str], lead: str) -> tuple[bool, str]:
    cur = lead
    for v in vals:
        if not _is_suspect_or_blank(v, cur):
            return False, cur
        cur = (cur + v)[:128]
    return True, cur


def _parse_obj(raw_data: str) -> Mapping[str, Any] | None:
    with suppress(ValueError):
        return obj if isinstance(obj := json.loads(raw_data), Mapping) else None
    return None


def _classify_event(ev_name: str, raw_data: str, lead: str) -> tuple[bool, str]:
    if not raw_data or raw_data == "[DONE]" or ev_name.startswith("codex."):
        return True, lead
    if (obj := _parse_obj(raw_data)) is None:
        return False, lead
    etype = str(obj.get("type") or ev_name or "").strip()
    if etype in _LIFECYCLE_EVENTS or etype.startswith("codex."):
        return True, lead
    if etype == "response.output_item.added":
        item = obj.get("item")
        return (str(item.get("type") or "") if isinstance(item, Mapping) else "") != "function_call", lead
    if etype in ("response.output_text.delta", "response.reasoning_summary_text.delta", "response.reasoning_text.delta"):
        d = obj.get("delta")
        return (_is_suspect_or_blank(d, lead), (lead + d)[:128]) if isinstance(d, str) else (False, lead)
    if etype == "content_block_start":
        cb = obj.get("content_block")
        return (str(cb.get("type") or "") if isinstance(cb, Mapping) else "") != "tool_use", lead
    if etype == "content_block_delta" and isinstance(d_obj := obj.get("delta"), Mapping):
        dt = str(d_obj.get("type") or "")
        val = d_obj.get("text") if dt == "text_delta" else (d_obj.get("thinking") if dt == "thinking_delta" else None)
        return (_is_suspect_or_blank(val, lead), (lead + val)[:128]) if isinstance(val, str) else (False, lead)
    if isinstance(choices := obj.get("choices"), list):
        texts: list[str] = []
        for ch in choices:
            if not isinstance(d := (ch.get("delta") if isinstance(ch, Mapping) else None), Mapping):
                continue
            if d.get("tool_calls") or d.get("function_call") or d.get("refusal"):
                return False, lead
            texts.extend(v for k in ("content", "reasoning_content", "reasoning") if isinstance(v := d.get(k), str) and v)
        return _check_texts(texts, lead)
    if isinstance(cands := obj.get("candidates"), list):
        g_texts: list[str] = []
        for cand in cands:
            content = cand.get("content") if isinstance(cand, Mapping) else None
            parts = content.get("parts") if isinstance(content, Mapping) and isinstance(content.get("parts"), list) else ()
            for part in (p for p in parts if isinstance(p, Mapping)):
                if "functionCall" in part or "inlineData" in part or "executableCode" in part:
                    return False, lead
                if isinstance(txt := part.get("text"), str) and txt:
                    g_texts.append(txt)
        return _check_texts(g_texts, lead)
    return False, lead


def _event_types(evs: list[tuple[str, str]]) -> list[str]:
    """Collect SSE/`type` names only (never payload text) for zero-content telemetry."""
    names: list[str] = []
    for ev_name, raw_data in evs:
        obj = _parse_obj(raw_data) if raw_data and raw_data != "[DONE]" else None
        raw_name = (obj.get("type") or ev_name) if isinstance(obj, Mapping) else ev_name
        name = raw_name if isinstance(raw_name, str) and raw_name in _TELEMETRY_EVENT_TYPES else "unknown"
        if name not in names:
            names.append(name)
    return names


def _is_heartbeat_only(evs: list[tuple[str, str]]) -> bool:
    for ev_name, raw_data in evs:
        if not raw_data:
            if ev_name in _HEARTBEAT_EVENTS:
                continue
            return False
        if raw_data == "[DONE]" or (obj := _parse_obj(raw_data)) is None:
            return False
        if str(obj.get("type") or ev_name or "").strip() not in _HEARTBEAT_EVENTS:
            return False
    return True


def is_holdable_sse_chunk(chunk: bytes, *, lead_text: str = "") -> tuple[bool, str]:
    cur_lead = lead_text
    for ev_name, raw_data in _extract_sse_events(chunk):
        hold, cur_lead = _classify_event(ev_name, raw_data, cur_lead)
        if not hold:
            return False, cur_lead
    return True, cur_lead


class PreCommitSseShield:
    """Buffer prelude frames; report bounded event types without changing released bytes."""

    def __init__(
        self, *, max_frames: int = DEFAULT_SHIELD_MAX_FRAMES, max_bytes: int = DEFAULT_SHIELD_MAX_BYTES,
        tap_mode: bool | None = None,
    ) -> None:
        self._max_frames, self._max_bytes = max(1, int(max_frames)), max(64, int(max_bytes))
        self._tap_mode = tap_mode
        self._buf: list[bytes] = []
        self._buf_bytes, self._lead_text, self._event_types = 0, "", []
        self._reported = False
        self._own_ctx, self._own_col = get_log_context(), get_event_collector()
        self.committed = False

    @property
    def buffered_count(self) -> int:
        return len(self._buf)

    @property
    def buffered_bytes(self) -> int:
        return self._buf_bytes

    def set_tap_mode(self, tap_mode: bool) -> None:
        """Record the translator mode for telemetry only (`tap` keeps upstream bytes byte-exact)."""
        self._tap_mode = bool(tap_mode)

    def _record_commit(self, reason: str, released: bytes, current: list[str]) -> None:
        if self._reported:
            return
        self._reported = True
        ev = {
            "severity": "INFO", "category": "stream_lifecycle", "event_code": EVENT_COMMIT,
            "source": "stream_precommit_shield", "field": "commit_reason",
            "message_redacted": "Pre-commit SSE shield released its buffer",
            "context": {
                "commit_reason": reason, "tap_mode": self._tap_mode,
                "buffered_frames": len(self._buf), "buffered_bytes": self._buf_bytes,
                "released_frames": len(self._buf) + (1 if released else 0),
                "released_bytes": self._buf_bytes + len(released),
                "held_event_types": self._event_types[:32], "trigger_event_types": current[:16],
            },
        }
        if self._own_col is not None:
            with bind_log_context(self._own_ctx, collector=self._own_col):
                record_context_event(ev)
        elif get_event_collector() is not None:
            record_context_event(ev)

    def accept(self, chunk: bytes) -> bytes:
        if not chunk or self.committed:
            return chunk
        events = _extract_sse_events(chunk)
        if _is_heartbeat_only(events):
            return b""
        hold, next_lead = is_holdable_sse_chunk(chunk, lead_text=self._lead_text)
        over_frames = len(self._buf) + 1 > self._max_frames
        over_bytes = self._buf_bytes + len(chunk) > self._max_bytes
        if hold and not over_frames and not over_bytes:
            self._buf.append(chunk)
            self._buf_bytes, self._lead_text = self._buf_bytes + len(chunk), next_lead
            self._event_types = list(dict.fromkeys([*self._event_types, *_event_types(events)]))
            return b""
        if not hold:
            reason = REASON_NON_HOLDABLE
        elif over_frames and over_bytes:
            reason = REASON_BOTH_LIMITS
        else:
            reason = REASON_FRAME_LIMIT if over_frames else REASON_BYTE_LIMIT
        out = b"".join((*self._buf, chunk))
        self._record_commit(reason, chunk, _event_types(events))
        self.committed = True
        self.discard()
        return out

    def flush(self) -> bytes:
        if not self._buf:
            return b""
        out = b"".join(self._buf)
        self._record_commit(REASON_EOF_FLUSH, b"", [])
        self.committed = True
        self.discard()
        return out

    def discard(self) -> None:
        self._buf.clear()
        self._buf_bytes, self._lead_text, self._event_types = 0, "", []
