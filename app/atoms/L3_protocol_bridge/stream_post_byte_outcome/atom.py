"""[ATOM] L3_protocol_bridge/stream_post_byte_outcome — Post-byte SSE error-script finalizer for mid-stream failures
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: owner | Inputs: OpenUpstreamStream, terminal error -> Outputs: (script_action, error_code, error_wire_shape, status)
"""
from __future__ import annotations

import time
from collections.abc import Mapping
from contextlib import suppress
from types import SimpleNamespace
from typing import Any

from app.atoms.L0_foundation.log_correlation import record_context_event
from app.atoms.L1_persistence.sqlite_tx import DbPath
from app.atoms.L2_domain.cache_pause import CACHE_PAUSE_CODE, probe_success
from app.atoms.L2_domain.error_script_custom_rules import match_custom_error_rule, record_cred_failure
from app.atoms.L2_domain.error_script_evidence import classify_evidence
from app.atoms.L2_domain.error_script_engine import (
    PRESET_SCRIPTS, ErrorScriptCursor, FailureClassification, classify_upstream_failure, persist_credential_success,
    persist_script_mutations, read_live_key_generation, sanitize_error_message, step_error_script,
)
from app.atoms.L2_domain.stream_health_guard import record_mid_stream_failure, record_mid_stream_success
from app.atoms.L3_protocol_bridge.bridge_diagnostics import summarize_upstream_error
from app.atoms.L3_protocol_bridge.bridge_error_response import record_rate_limit
from app.atoms.L3_protocol_bridge.log_event_codec import extract_sse_error_status
from app.atoms.L3_protocol_bridge.upstream_attempt_io import classify_and_record_turn_failure, note_turn_success
from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions, OpenUpstreamStream, _f


def finalize_post_byte_stream_outcome(
    open_stream: OpenUpstreamStream, *, session_id: str, turn_id: str, turn_source: str, db_path: DbPath | None,
    stream_ok: bool, aborted: bool = False, err_cls: str = "stream_error", terminal_error: Mapping[str, Any] | None = None,
    err_msg: str = "", ts: float | None = None, duration_s: float | None = None,
) -> tuple[str, str, Any, int]:
    """Apply post-byte success bookkeeping or the mid-stream error script for an already committed stream."""
    now_ts = time.time() if ts is None else float(ts)
    cred, leg, prov = open_stream.cred, open_stream.leg, open_stream.provider
    cid = str(_f(cred, "id") or _f(cred, "cred_id") or "")
    gen0 = int(_f(cred, 'key_generation') or _f(leg, 'key_generation') or 1)
    kfp, lid, pid = str(_f(cred, "key_fingerprint", "") or ""), str(_f(leg, "id", "") or ""), str(_f(prov, "id", "") or "")
    t_opts = ExecutionOptions(db_path=db_path, session_id=session_id, turn_id=turn_id, turn_source=turn_source)
    if stream_ok:
        probe_success(pid, cid, gen0)
        persist_credential_success(db_path, cid, now_ts)
        note_turn_success(t_opts, provider_id=pid, leg_id=lid, cred_id=cid, key_fingerprint=kfp, ts=now_ts)
        record_mid_stream_success(lid, cid, duration_s=duration_s)
        return "", "", None, 200
    if aborted:
        return "", "", None, 499
    if err_cls == "router_deadline":
        return "stop", "router_deadline", None, 504
    clean_err = sanitize_error_message(err_msg, known_secrets=open_stream.known_secrets)
    evidence = classify_evidence(terminal_error, message=clean_err)
    live_gen = gen0
    with suppress(Exception):
        live_gen = read_live_key_generation(db_path, cid, gen0)
    rate_code = ''
    if terminal_error is not None and evidence.status == 429:
        kind = 'insufficient_quota' if terminal_error.get('code') == 'insufficient_quota' else evidence.wire_code
        rate_code = record_rate_limit(pid=pid, lid=lid, cid=cid, gen=gen0, current=live_gen, headers=dict(open_stream.response.headers),
                                      now=now_ts, original=open_stream.response.status_code, kind=kind, action='stop', post_commit=True)
    if rate_code == CACHE_PAUSE_CODE:
        shape = summarize_upstream_error(429, terminal_error, dst_proto=open_stream.resolved_bridge.up_proto,
                                         known_secrets=open_stream.known_secrets)
        return 'stop', rate_code, shape, 429
    sse_st = extract_sse_error_status(terminal_error) if terminal_error is not None else 502
    if rate_code:
        sse_st = 429
    final_st = 504 if err_cls == "timeout" else (sse_st if 400 <= sse_st <= 599 else 502)
    if terminal_error is not None and evidence.loop:
        shape = summarize_upstream_error(final_st, terminal_error, dst_proto=open_stream.resolved_bridge.up_proto,
                                         known_secrets=open_stream.known_secrets)
        return "stop", "request_loop_detected", shape, final_st
    ctype = str(_f(cred, "cred_type", "api_key") or "api_key")
    if terminal_error is not None:
        with suppress(Exception):
            cand = SimpleNamespace(leg=leg, provider=prov, credentials=(cred,) if cred is not None else ())
            classify_and_record_turn_failure(
                cand=cand, cid=cid, st=sse_st, clean_err=clean_err, net_exc=None, ctype=ctype, ts=now_ts,
                opts=t_opts, sse_terminal=True, terminal_error=terminal_error)
    script = _f(leg, "error_script") or PRESET_SCRIPTS.get(str(_f(leg, "error_script_preset") or "standard"))
    cls_base = classify_upstream_failure(
        status_code=final_st, body_text=clean_err, is_timeout=(err_cls == "timeout"), is_oauth=(ctype == "oauth"),
        billing_mode=str(_f(prov, "billing_mode", "topup") or "topup"), reset_day=_f(prov, "reset_day", 1),
        sse_terminal=(terminal_error is not None), terminal_error=terminal_error, now=now_ts)
    matched_cr = match_custom_error_rule(script, status_code=final_st, body_text=clean_err, stream_started=False)
    eff_cls = FailureClassification(
        cls_base.error_class if matched_cr is not None else "stream_error", cls_base.failure_kind or "stream_error", final_st,
        is_oauth=(ctype == "oauth"), quota_exhausted_until=cls_base.quota_exhausted_until,
        force_stop=False, reason=clean_err or "mid-stream error")
    streak = record_cred_failure(cid, lid) if cid else 1
    dec = step_error_script(ErrorScriptCursor(lid, cid, gen0, (cid,), 0, 0, 0), eff_cls, script, available_keys=(),
                            current_key_generation=live_gen, now=now_ts, body_text=clean_err, consecutive_failures=streak)
    with suppress(Exception):
        persist_script_mutations(db_path, dec, pid, clean_err, now_ts, True)
    if dec.matched_rule_id:
        record_context_event({
            "severity": "INFO", "category": "error_script", "event_code": "NH_ES_CUSTOM_RULE_MATCHED",
            "source": "stream_post_byte_outcome", "leg_id": lid, "provider_id": pid,
            "message_redacted": f"Custom error rule matched mid-stream: {dec.matched_rule_name or dec.matched_rule_id}",
            "context": {"rule_id": dec.matched_rule_id, "rule_name": dec.matched_rule_name, "post_byte": True}})
    burst_cnt, burst_cd = record_mid_stream_failure(lid, cid, now=now_ts)
    if burst_cd > 0.0:
        cd_s = round(max(0.0, burst_cd - now_ts), 1)
        record_context_event({
            "severity": "WARNING", "category": "stream_health", "event_code": "NH_STREAM_BURST_COOLDOWN",
            "source": "stream_post_byte_outcome", "leg_id": lid, "provider_id": pid, "field": "credential",
            "message_redacted": f"Adaptive mid-stream burst cooldown triggered ({burst_cnt} failures)",
            "context": {"cred_id": cid, "burst_count": burst_cnt, "cooldown_until": round(burst_cd, 3), "cooldown_seconds": cd_s}})
    err_ws = summarize_upstream_error(final_st, terminal_error if terminal_error is not None else clean_err,
                                      dst_proto=str(getattr(open_stream.resolved_bridge, "up_proto", "") or ""),
                                      known_secrets=open_stream.known_secrets)
    err_code = str((terminal_error or {}).get("code") or (terminal_error or {}).get("type") or "")
    return dec.script_action or "stop", rate_code or err_code, err_ws, final_st
