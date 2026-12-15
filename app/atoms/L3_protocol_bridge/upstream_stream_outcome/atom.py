"""[ATOM] L3_protocol_bridge/upstream_stream_outcome — Stream/non-stream 2xx handoff and failure error-script persistence
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: owner | Inputs: OpenUpstreamStream / raw_d, failure metadata -> Outputs: UpstreamExecutionOutcome | failure tuple
"""
from __future__ import annotations

import asyncio
import copy
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import replace
from typing import Any

import httpx
from protocol_bridge import DiagnosticWarning, RequestTranslation

from app.atoms.L0_foundation.log_correlation import get_log_context, record_context_event
from app.atoms.L2_domain.cache_pause import CACHE_PAUSE_CODE
from app.atoms.L2_domain.error_script_custom_rules import match_custom_error_rule, record_cred_failure
from app.atoms.L2_domain.error_script_engine import (
    ErrorScriptCursor, ErrorScriptDecision, FailureClassification, guard_stream_failure,
    persist_credential_success, persist_script_mutations, read_live_key_generation,
    sanitize_error_message, step_error_script,
)
from app.atoms.L3_protocol_bridge.bridge_client_pool import ResolvedLegBridge
from app.atoms.L3_protocol_bridge.bridge_diagnostics import serialize_warnings, summarize_upstream_error
from app.atoms.L3_protocol_bridge.bridge_error_response import record_rate_limit, safe_response_headers
from app.atoms.L3_protocol_bridge.upstream_attempt_io import classify_and_record_turn_failure, note_turn_success
from app.atoms.L3_protocol_bridge.upstream_exec_types import (
    AttemptTrace, ExecutionOptions, OpenUpstreamStream, StreamConsumerResult,
    UpstreamExecutionOutcome, _f, _req_id_hdr,
)


def _att_meta(cand: Any, ano: int) -> tuple[str, str]:
    ctx = get_log_context()
    uid = f"{ctx.request_id}:a{ano}" if ctx is not None and ctx.request_id else ""
    wid = str(getattr(getattr(cand, "gate", None), "matched_window_id", "") or "")
    return uid, wid


class _SseTerminalError(RuntimeError):
    sse_terminal = True

    def __init__(self, message: str, *, terminal_error: dict[str, Any]) -> None:
        super().__init__(message)
        self.code = str(terminal_error.get("code") or terminal_error.get("type") or "")
        self.terminal_error = terminal_error


def handle_non_stream_success(
    *, st: int, raw_d: dict[str, Any], bs_res: StreamConsumerResult | None, cand: Any, cred: Any,
    rb: ResolvedLegBridge | None, eff_tx: RequestTranslation | None, eff_iid: str, attempts: list[AttemptTrace],
    secrets: list[str], warnings: list[DiagnosticWarning], had_err: bool, rc11: bool, e_url: str,
    e_hdrs: dict[str, str], pay: dict[str, Any], rh: dict[str, str], ms: float, dst_p: str, cid: str,
    kfp: str, kmask: str, ts: float, opts: ExecutionOptions, att_warnings: tuple[DiagnosticWarning, ...] = (),
) -> UpstreamExecutionOutcome:
    lid, pid, mid = str(_f(cand.leg, "id", "")), str(_f(cand.provider, "id", "")), str(_f(cand.leg, "model_id", ""))
    persist_credential_success(opts.db_path, cid, ts)
    note_turn_success(opts, provider_id=pid, leg_id=lid, cred_id=cid, key_fingerprint=kfp, ts=ts)
    bs_warns = bs_res.warnings if bs_res is not None and bs_res.warnings else ()
    warnings.extend(bs_warns)
    att_w = tuple(serialize_warnings((*att_warnings, *bs_warns)))
    sfx = eff_tx.action_suffix if eff_tx else ""
    pw = eff_tx.payload if eff_tx else pay
    prid = _req_id_hdr(rh) or str(raw_d.get("id") or "")
    ano = len(attempts) + 1
    uid, wid = _att_meta(cand, ano)
    attempts.append(AttemptTrace(
        ano, lid, pid, mid, cid, eff_iid, dst_p, kfp, kmask,
        "upstream_call", "", st, "", "", "", rc11, e_url, sfx,
        dict(e_hdrs), copy.deepcopy(pw), False, prid, ms, ts, warnings=att_w,
        attempt_uid=uid, matched_window_id=wid,
    ))
    return UpstreamExecutionOutcome(
        True, st, "recovered" if (had_err or rc11) else "success",
        response_headers=safe_response_headers(rh, secrets), raw_json=raw_d, buffered_stream=bs_res,
        leg=cand.leg, provider=cand.provider, cred=cred, gate=cand.gate,
        resolved_bridge=rb, effective_tx=eff_tx, attempts=tuple(attempts),
        known_secrets=tuple(secrets), warnings=tuple(warnings),
    )


async def handle_stream_success(
    *, resp: httpx.Response, cand: Any, cred: Any, rb: ResolvedLegBridge, eff_tx: RequestTranslation, eff_iid: str,
    attempts: list[AttemptTrace], secrets: list[str], warnings: list[DiagnosticWarning], had_err: bool, rc11: bool,
    e_url: str, e_hdrs: dict[str, str], rh: dict[str, str], ms: float, dst_p: str, cid: str, kfp: str, kmask: str,
    ts: float, opts: ExecutionOptions, rel: Callable[[], None],
    stream_consumer: Callable[[OpenUpstreamStream], Awaitable[StreamConsumerResult]] | None,
    att_warnings: tuple[DiagnosticWarning, ...] = (),
) -> tuple[bool, UpstreamExecutionOutcome | None, int, str, BaseException | None, Any, dict[str, Any] | None, float]:
    lid, pid, mid = str(_f(cand.leg, "id", "")), str(_f(cand.provider, "id", "")), str(_f(cand.leg, "model_id", ""))
    eff_iid = eff_tx.issuer_id or eff_iid
    rh = safe_response_headers(rh, secrets)
    os_obj = OpenUpstreamStream(
        resp, cand.leg, cand.provider, cred, cand.gate, rb, eff_tx, eff_iid,
        tuple(attempts), tuple(secrets), had_err or rc11, tuple(warnings), rel,
    )
    try:
        ano = len(attempts) + 1
        uid, wid = _att_meta(cand, ano)
        trace_status = resp.status_code if stream_consumer is None else 200
        prov_t = AttemptTrace(
            ano, lid, pid, mid, cid, eff_iid, dst_p, kfp, kmask, "upstream_call", "", trace_status,
            "", "", "", rc11, e_url, eff_tx.action_suffix, dict(e_hdrs), copy.deepcopy(eff_tx.payload),
            True, _req_id_hdr(rh), ms, ts, warnings=tuple(serialize_warnings(att_warnings)),
            attempt_uid=uid, matched_window_id=wid,
        )
        os_obj.attempts = (*attempts, prov_t)
        if stream_consumer is None:
            persist_credential_success(opts.db_path, cid, ts)
            note_turn_success(opts, provider_id=pid, leg_id=lid, cred_id=cid, key_fingerprint=kfp, ts=ts)
            attempts.append(prov_t)
            out = UpstreamExecutionOutcome(
                True, resp.status_code, "recovered" if (had_err or rc11) else "success",
                response_headers=rh, open_stream=os_obj, leg=cand.leg, provider=cand.provider,
                cred=cred, gate=cand.gate, resolved_bridge=rb, effective_tx=eff_tx,
                attempts=os_obj.attempts, known_secrets=tuple(secrets), warnings=tuple(warnings),
            )
            return True, out, 0, "", None, None, None, ms
        t_s0 = time.perf_counter()
        cres = await stream_consumer(os_obj)
    except BaseException:
        await os_obj.aclose()
        raise
    if cres.live_iter is None or not cres.ok:
        await os_obj.aclose()
    total_ms = ms + (time.perf_counter() - t_s0) * 1000.0
    warnings.extend(cres.warnings)
    if cres.ok:
        try:
            if cres.live_iter is None:
                persist_credential_success(opts.db_path, cid, ts)
                note_turn_success(opts, provider_id=pid, leg_id=lid, cred_id=cid, key_fingerprint=kfp, ts=ts)
            w_all = tuple(serialize_warnings((*att_warnings, *cres.warnings)))
            attempts.append(replace(prov_t, latency_ms=total_ms, warnings=w_all))
        except BaseException:
            if cres.live_iter is not None and callable(acl := getattr(cres.live_iter, "aclose", None)):
                with suppress(BaseException):
                    await acl()
            await os_obj.aclose()
            raise
        out = UpstreamExecutionOutcome(
            True, 200, "recovered" if (had_err or rc11) else "success",
            response_headers=rh, buffered_stream=cres, leg=cand.leg, provider=cand.provider,
            cred=cred, gate=cand.gate, resolved_bridge=rb, effective_tx=eff_tx,
            attempts=tuple(attempts), known_secrets=tuple(secrets), warnings=tuple(warnings),
        )
        return True, out, 0, "", None, None, None, total_ms
    st = cres.status_code or 502
    err_txt = cres.error_message or "Upstream stream incomplete"
    keep_terminal = opts.stream_recovery_budget is not None or opts.unified_stream_errors
    if cres.terminal_error is not None and (keep_terminal or cres.error_class != "timeout" and st != 504):
        net_exc: BaseException | None = _SseTerminalError(err_txt, terminal_error=cres.terminal_error)
    elif st == 504 or cres.error_class == "timeout":
        net_exc = TimeoutError(err_txt)
    else:
        net_exc = None
    err_ws = cres.error_wire_shape
    if err_ws is None and cres.terminal_error is not None:
        err_ws = summarize_upstream_error(st, cres.terminal_error, dst_proto=dst_p, known_secrets=secrets)
    return False, None, st, err_txt, net_exc, err_ws, cres.wire_trace, total_ms


def handle_attempt_failure(
    *,
    attempt_no: int, cand: Any, cid: str, eff_iid: str, kfp: str, kmask: str, ctype: str,
    gen0: int, cur: ErrorScriptCursor, script: Any, st: int, err_txt: str,
    net_exc: BaseException | None, rh: dict[str, str], e_url: str,
    eff_tx: RequestTranslation | None, e_hdrs: dict[str, str], pay: dict[str, Any],
    up_st: bool, ms: float, dst_p: str, ts: float, secrets: list[str], opts: ExecutionOptions, rc11: bool, failure_ts: float | None = None,
    att_warnings: tuple[DiagnosticWarning, ...] = (), error_wire_shape: Any = None,
) -> tuple[ErrorScriptDecision, FailureClassification, str, int, AttemptTrace]:
    fail_ts = ts if failure_ts is None else float(failure_ts)
    lid, pid, mid = str(_f(cand.leg, "id", "")), str(_f(cand.provider, "id", "")), str(_f(cand.leg, "model_id", ""))
    eff_wire = error_wire_shape
    if eff_wire is None and st >= 400:
        eff_wire = summarize_upstream_error(st, err_txt, dst_proto=dst_p, known_secrets=secrets)
    evidence = sanitize_error_message(err_txt or net_exc, known_secrets=secrets, max_length=0)
    clean_err = evidence[:2000]
    recovery = opts.stream_recovery_budget
    unified = opts.unified_stream_errors and (up_st or recovery is not None)
    if unified and st == 429 and isinstance(net_exc, _SseTerminalError):
        # Preserve structured quota evidence even when the SSE message only says "denied".
        evidence = f'{net_exc.code} {evidence}'
    cls = classify_and_record_turn_failure(
        cand=cand, cid=cid, st=st, clean_err=evidence, net_exc=net_exc, ctype=ctype, ts=ts, opts=opts,
    )
    live_gen = read_live_key_generation(opts.db_path, cid, gen0)
    paused = cls.failure_kind == CACHE_PAUSE_CODE
    if unified:
        cls = guard_stream_failure(
            cls, status=st, body=evidence, exc=net_exc, is_oauth=ctype == 'oauth',
            limited=recovery is not None and recovery.limit is not None,
        )
    elif recovery is not None and not paused:
        cls, script = recovery.failure_policy(cls, script,
            lid=lid, cid=cid, st=st, message=evidence, exc=net_exc, retry_count=cur.key_retry_count)
    skip_streak = paused or (
        (unified and (cls.force_stop or cls.force_next_leg)) or cls.error_class in ("ssrf_blocked", "turn_limit")
        or cls.failure_kind in ("client_not_allowed", "provider_quota_exhausted", "dns_resolution_failed", "upstream_route_loop")
        or (cls.is_client_4xx and match_custom_error_rule(script, status_code=cls.status_code, body_text=evidence) is None)
    )
    streak = 1 if skip_streak else record_cred_failure(cid, lid)
    dec = step_error_script(
        cur, cls, script, available_keys=cand.credentials, current_key_generation=live_gen,
        now=fail_ts, response_headers=rh, body_text=evidence, consecutive_failures=streak, unified=unified,
    )
    code = 'request_loop_detected' if cls.failure_kind == 'upstream_route_loop' else str(getattr(net_exc, 'code', '') or '')
    if cls.status_code == 429 and cls.failure_kind != 'turn_limit_reached':
        code = record_rate_limit(pid=pid, lid=lid, cid=cid, gen=gen0, current=live_gen, headers=rh, now=fail_ts,
                                 original=200 if isinstance(net_exc, _SseTerminalError) else st,
                                 kind=cls.failure_kind, action=dec.directive)
        clean_err = CACHE_PAUSE_CODE if paused else clean_err
    persist_script_mutations(opts.db_path, dec, pid, clean_err, fail_ts, opts.refresh_snapshot)
    event = {"category": "error_script", "source": "upstream_stream_outcome", "leg_id": lid, "provider_id": pid}
    if dec.matched_rule_id:
        record_context_event({
            **event, "severity": "INFO", "event_code": "NH_ES_CUSTOM_RULE_MATCHED",
            "message_redacted": f"Custom error rule matched: {dec.matched_rule_name or dec.matched_rule_id}",
            "context": {"rule_id": dec.matched_rule_id, "rule_name": dec.matched_rule_name,
                        "directive": dec.directive, "retry_delay_ms": dec.retry_delay_ms},
        })
    if dec.cap_reached:
        record_context_event({
            **event, "severity": "WARNING", "event_code": "NH_ES_CAP_REACHED",
            "message_redacted": f"Error script cap reached: {dec.cap_reached}",
            "context": {"cap_reached": dec.cap_reached, "directive": dec.directive},
        })
    uid, wid = _att_meta(cand, attempt_no)
    trace = AttemptTrace(
        attempt_no, lid, pid, mid, cid, eff_iid, dst_p, kfp, kmask,
        "upstream_call", "", st or (504 if cls.error_class == "timeout" else 502),
        cls.error_class, clean_err, dec.script_action, rc11, e_url,
        eff_tx.action_suffix if eff_tx else "", dict(e_hdrs),
        copy.deepcopy(eff_tx.payload if eff_tx else pay), up_st, _req_id_hdr(rh), ms, ts,
        warnings=tuple(serialize_warnings(att_warnings)), error_wire_shape=eff_wire,
        error_code=cls.failure_kind if cls.failure_kind == 'turn_limit_reached' else code,
        attempt_uid=uid, cap_reached=bool(dec.cap_reached), matched_window_id=wid,
    )
    keep_status = cls.status_code == 429 or (unified or recovery is not None) and 400 <= cls.status_code < 500 and cls.error_class != '5xx'
    last_st = cls.status_code if cls.is_client_4xx or keep_status else (
        504 if cls.error_class == 'timeout' or st == 504 else 502)
    return dec, cls, clean_err, last_st, trace

async def maybe_sleep_retry(delay_ms: int) -> None:
    if delay_ms > 0:
        await asyncio.sleep(min(30.0, float(delay_ms) / 1000.0))
