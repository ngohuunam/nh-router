"""[ATOM] L3_protocol_bridge/stream_precommit_shield — Pre-commit SSE buffer shield and post-byte error-script finalizer
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: owner | Inputs: SSE frame bytes, OpenUpstreamStream, terminal error -> Outputs: gated bytes, (action, code, wire_shape, status)
"""
from __future__ import annotations

import json
import time
from collections.abc import Mapping
from contextlib import suppress
from types import SimpleNamespace
from typing import Any

from app.atoms.L0_foundation.log_correlation import record_context_event
from app.atoms.L1_persistence.sqlite_tx import DbPath
from app.atoms.L2_domain.error_script_custom_rules import match_custom_error_rule, record_cred_failure
from app.atoms.L2_domain.error_script_engine import (
    PRESET_SCRIPTS, ErrorScriptCursor, FailureClassification, classify_upstream_failure, persist_credential_success,
    persist_script_mutations, read_live_key_generation, sanitize_error_message, step_error_script,
)
from app.atoms.L2_domain.stream_health_guard import record_mid_stream_failure, record_mid_stream_success
from app.atoms.L3_protocol_bridge.bridge_diagnostics import summarize_upstream_error
from app.atoms.L3_protocol_bridge.log_event_codec import extract_sse_error_status
from app.atoms.L3_protocol_bridge.upstream_attempt_io import classify_and_record_turn_failure, note_turn_success
from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions, OpenUpstreamStream, _f

DEFAULT_SHIELD_MAX_FRAMES: int = 16
DEFAULT_SHIELD_MAX_BYTES: int = 4096

_HEARTBEAT_EVENTS: frozenset[str] = frozenset({"keepalive", "heartbeat"})
_LIFECYCLE_EVENTS: frozenset[str] = _HEARTBEAT_EVENTS | frozenset({
    "response.created", "response.in_progress", "response.queued", "response.content_part.added",
    "response.output_text.done", "response.content_part.done", "response.output_item.done",
    "response.reasoning_summary_part.added", "response.reasoning_summary_part.done", "response.metadata",
    "codex.rate_limits", "codex.response.metadata", "responsesapi.websocket_timing", "message_start", "content_block_stop", "ping",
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
    def __init__(self, *, max_frames: int = DEFAULT_SHIELD_MAX_FRAMES, max_bytes: int = DEFAULT_SHIELD_MAX_BYTES) -> None:
        self._max_frames, self._max_bytes = max(1, int(max_frames)), max(64, int(max_bytes))
        self._buf: list[bytes] = []
        self._buf_bytes, self._lead_text, self.committed = 0, "", False

    @property
    def buffered_count(self) -> int:
        return len(self._buf)

    def accept(self, chunk: bytes) -> bytes:
        if not chunk or self.committed:
            return chunk
        if _is_heartbeat_only(_extract_sse_events(chunk)):
            return b""
        hold, next_lead = is_holdable_sse_chunk(chunk, lead_text=self._lead_text)
        if hold and (len(self._buf) + 1 <= self._max_frames) and (self._buf_bytes + len(chunk) <= self._max_bytes):
            self._buf.append(chunk)
            self._buf_bytes, self._lead_text = self._buf_bytes + len(chunk), next_lead
            return b""
        self.committed = True
        out = b"".join((*self._buf, chunk))
        self.discard()
        return out

    def flush(self) -> bytes:
        if not self._buf:
            return b""
        self.committed = True
        out = b"".join(self._buf)
        self.discard()
        return out

    def discard(self) -> None:
        self._buf.clear()
        self._buf_bytes, self._lead_text = 0, ""


def finalize_post_byte_stream_outcome(
    open_stream: OpenUpstreamStream, *, session_id: str, turn_id: str, turn_source: str, db_path: DbPath | None,
    stream_ok: bool, aborted: bool = False, err_cls: str = "stream_error", terminal_error: Mapping[str, Any] | None = None,
    err_msg: str = "", ts: float | None = None, duration_s: float | None = None,
) -> tuple[str, str, Any, int]:
    now_ts = time.time() if ts is None else float(ts)
    cred, leg, prov = open_stream.cred, open_stream.leg, open_stream.provider
    cid = str(_f(cred, "id") or _f(cred, "cred_id") or "")
    kfp, lid, pid = str(_f(cred, "key_fingerprint", "") or ""), str(_f(leg, "id", "") or ""), str(_f(prov, "id", "") or "")
    t_opts = ExecutionOptions(db_path=db_path, session_id=session_id, turn_id=turn_id, turn_source=turn_source)
    if stream_ok:
        persist_credential_success(db_path, cid, now_ts)
        note_turn_success(t_opts, provider_id=pid, leg_id=lid, cred_id=cid, key_fingerprint=kfp, ts=now_ts)
        record_mid_stream_success(lid, cid, duration_s=duration_s)
        return "", "", None, 200
    if aborted:
        return "", "", None, 499
    sse_st = extract_sse_error_status(terminal_error) if terminal_error is not None else 502
    final_st = 504 if err_cls == "timeout" else (sse_st if 400 <= sse_st <= 599 else 502)
    clean_err = sanitize_error_message(err_msg, known_secrets=open_stream.known_secrets)
    ctype = str(_f(cred, "cred_type", "api_key") or "api_key")
    if terminal_error is not None:
        with suppress(Exception):
            cand = SimpleNamespace(leg=leg, provider=prov, credentials=(cred,) if cred is not None else ())
            classify_and_record_turn_failure(
                cand=cand, cid=cid, st=sse_st, clean_err=clean_err, net_exc=None, ctype=ctype, ts=now_ts, opts=t_opts, sse_terminal=True)
    script = _f(leg, "error_script") or PRESET_SCRIPTS.get(str(_f(leg, "error_script_preset") or "standard"))
    cls_base = classify_upstream_failure(
        status_code=final_st, body_text=clean_err, is_timeout=(err_cls == "timeout"), is_oauth=(ctype == "oauth"),
        billing_mode=str(_f(prov, "billing_mode", "topup") or "topup"), reset_day=_f(prov, "reset_day", 1),
        sse_terminal=(terminal_error is not None), now=now_ts)
    matched_cr = match_custom_error_rule(script, status_code=final_st, body_text=clean_err, stream_started=False)
    eff_cls = FailureClassification(
        cls_base.error_class if matched_cr is not None else "stream_error", cls_base.failure_kind or "stream_error", final_st,
        is_oauth=(ctype == "oauth"), quota_exhausted_until=cls_base.quota_exhausted_until,
        force_stop=False, reason=clean_err or "mid-stream error")
    streak = record_cred_failure(cid, lid) if cid else 1
    live_gen = gen0 = int(_f(cred, "key_generation") or _f(leg, "key_generation") or 1)
    with suppress(Exception):
        live_gen = read_live_key_generation(db_path, cid, gen0)
    dec = step_error_script(ErrorScriptCursor(lid, cid, gen0, (cid,), 0, 0, 0), eff_cls, script, available_keys=(),
                            current_key_generation=live_gen, now=now_ts, body_text=clean_err, consecutive_failures=streak)
    with suppress(Exception):
        persist_script_mutations(db_path, dec, pid, clean_err, now_ts, True)
    if dec.matched_rule_id:
        record_context_event({
            "severity": "INFO", "category": "error_script", "event_code": "NH_ES_CUSTOM_RULE_MATCHED",
            "source": "stream_precommit_shield", "leg_id": lid, "provider_id": pid,
            "message_redacted": f"Custom error rule matched mid-stream: {dec.matched_rule_name or dec.matched_rule_id}",
            "context": {"rule_id": dec.matched_rule_id, "rule_name": dec.matched_rule_name, "post_byte": True}})
    burst_cnt, burst_cd = record_mid_stream_failure(lid, cid, now=now_ts)
    if burst_cd > 0.0:
        cd_s = round(max(0.0, burst_cd - now_ts), 1)
        record_context_event({
            "severity": "WARNING", "category": "stream_health", "event_code": "NH_STREAM_BURST_COOLDOWN",
            "source": "stream_precommit_shield", "leg_id": lid, "provider_id": pid, "field": "credential",
            "message_redacted": f"Adaptive mid-stream burst cooldown triggered ({burst_cnt} failures)",
            "context": {"cred_id": cid, "burst_count": burst_cnt, "cooldown_until": round(burst_cd, 3), "cooldown_seconds": cd_s}})
    err_ws = summarize_upstream_error(final_st, terminal_error if terminal_error is not None else clean_err,
                                      dst_proto=str(getattr(open_stream.resolved_bridge, "up_proto", "") or ""),
                                      known_secrets=open_stream.known_secrets)
    err_code = str((terminal_error or {}).get("code") or (terminal_error or {}).get("type") or "")
    return dec.script_action or "stop", err_code, err_ws, final_st
