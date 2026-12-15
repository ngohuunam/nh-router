"""[ATOM] L3_protocol_bridge/upstream_http_executor — Failover route execution loop and media passthrough
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: owner | Inputs: InboundContext, RouteSelection, httpx.AsyncClient, SidecarStore -> Outputs: UpstreamExecutionOutcome
"""
from __future__ import annotations

import copy
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import replace
from typing import Any

import httpx
from protocol_bridge import (CapabilityViolationError, InvalidProtocolPayloadError,
    RequestTranslation, SidecarStore, build_recovery_request)

from app.atoms.L2_domain.session_continuity import BudgetLimit
from app.atoms.L3_protocol_bridge.continuity_route import RouteGuard, eligible_candidate
from app.atoms.L2_domain.error_script_engine import MAX_TOTAL_ATTEMPTS, PRESET_SCRIPTS, ErrorScriptCursor, sanitize_error_message
from app.atoms.L2_domain.routing_selector import RouteSelection
from app.atoms.L2_domain.turn_limit_policy import build_turn_limit_400_payload, is_leg_stop_on_turn_limit
from app.atoms.L3_protocol_bridge.bridge_client_pool import (ResolvedLegBridge, get_async_http_client,
    get_protocol_sidecar, resolve_leg_capabilities)
from app.atoms.L0_foundation.log_correlation import get_log_context
from app.atoms.L3_protocol_bridge.inbound_adapter import InboundContext
from app.atoms.L3_protocol_bridge.outbound_translator import OutboundClientError, OutboundCredentialError, OutboundLegPolicyError
from app.atoms.L3_protocol_bridge.upstream_attempt_io import (bind_attempt_log_context,
    handle_non_stream_response, prepare_attempt_wire, resolve_turn_opts, sync_attempt_log_context)
from app.atoms.L3_protocol_bridge.upstream_exec_types import (AttemptTrace, ExecutionOptions, OpenUpstreamStream,
    StreamConsumerResult, UpstreamExecutionOutcome, _cid, _f)
from app.atoms.L3_protocol_bridge.upstream_http_probe import send_upstream_attempt
from app.atoms.L3_protocol_bridge.stream_recovery_budget import bounded_send
from app.atoms.L3_protocol_bridge.replay_route import ReplayBlocked
from app.atoms.L3_protocol_bridge.upstream_stream_outcome import (
    handle_attempt_failure, handle_non_stream_success, handle_stream_success, maybe_sleep_retry)
from app.atoms.L3_protocol_bridge.wire_trace_recorder import last_dispatched_attempt

async def _run_route(
    selection: RouteSelection, *, inbound: InboundContext | None, endpoint_path: str,
    media_payload: Mapping[str, Any] | None, http_client: httpx.AsyncClient | None, sidecar: SidecarStore | None,
    options: ExecutionOptions | None, stream_consumer: Callable[[OpenUpstreamStream], Awaitable[StreamConsumerResult]] | None,
    non_stream_translator: Callable[[dict[str, Any], ResolvedLegBridge, RequestTranslation], StreamConsumerResult] | None = None,
) -> UpstreamExecutionOutcome:
    opts = resolve_turn_opts(options or ExecutionOptions(), inbound)
    if selection.blocked_status in (403, 422):
        ec = "4xx" if selection.blocked_status == 422 else "403"
        body = {"error": {"message": selection.reason, "code": selection.outcome_category}}
        return UpstreamExecutionOutcome(False, selection.blocked_status, selection.outcome_category, ec, selection.reason, body)
    client = http_client or get_async_http_client()
    sc = sidecar if sidecar is not None else get_protocol_sidecar()
    ts = time.time() if opts.now_ts is None else float(opts.now_ts)
    attempts, warnings, secrets = [], [], []
    had_err, last_st, last_err = False, 502, ""
    last_cls, last_body, last_cap_err, last_resp_err_body, last_stream_wt, last_headers = None, None, None, None, None, {}
    excluded_creds: set[str] = set()

    def _fail(st: int, cat: str, ec: str, em: str, body: dict[str, Any] | None = None,
              rh: dict[str, str] | None = None, stream_wire_trace: dict[str, Any] | None = None) -> UpstreamExecutionOutcome:
        err_ws = body.get("wire_shape") if isinstance(body, Mapping) else None
        return UpstreamExecutionOutcome(False, st, cat, ec, em, body or {"error": {"message": em, "type": ec}}, rh or {},
            attempts=tuple(attempts), known_secrets=tuple(secrets), warnings=tuple(warnings),
            error_wire_shape=err_ws, stream_wire_trace=stream_wire_trace)

    ctx, tpl_name = get_log_context(), str(_f(selection.template, "name", ""))
    guard = RouteGuard(opts, inbound)
    try:
        guard.replay.bind(selection.candidates, sc)
    except OutboundClientError as exc:
        return _fail(exc.http_status, 'client_4xx', '4xx', str(exc), exc.to_error_dict())
    opts, limited, limited_trace = replace(opts, continuity=guard.budget), None, None
    for index, cand in enumerate(selection.candidates):
        lid, pid, mid = str(_f(cand.leg, "id", "")), str(_f(cand.provider, "id", "")), str(_f(cand.leg, "model_id", ""))
        wid = str(cand.gate.matched_window_id or "")
        cand, stop = eligible_candidate(cand, opts, ts, excluded_creds, attempts, tpl_name)
        if stop:
            return _fail(400, 'client_4xx', 'turn_limit', *stop)
        if cand is None or guard.skip(pid, lid, selection.candidates[index+1:], opts, ts, excluded_creds):
            continue
        try:
            rb = resolve_leg_capabilities(cand.provider, cand.leg, strict_config=False) if inbound is not None else None
        except CapabilityViolationError as exc:
            last_cap_err, had_err = OutboundLegPolicyError(exc), True
            guard.capability_failure(attempts, cand, last_cap_err, secrets, ts)
            continue
        c0 = cand.credentials[0]
        c0_id, gen0 = _cid(c0), int(_f(c0, "key_generation") or _f(cand.leg, "key_generation") or 1)
        cur = ErrorScriptCursor(lid, c0_id, gen0, (c0_id,), total_attempts=guard.budget.dispatches)
        script = _f(cand.leg, "error_script") or PRESET_SCRIPTS.get(str(_f(cand.leg, "error_script_preset") or "standard"))
        while guard.budget.dispatches < MAX_TOTAL_ATTEMPTS:
            cred = next((c for c in cand.credentials if _cid(c) == cur.current_cred_id), c0)
            cid, kfp = _cid(cred), str(_f(cred, "key_fingerprint", ""))
            kmask, ctype = str(_f(cred, "masked_value", "")), str(_f(cred, "cred_type", "api_key"))
            tr, err_body, err_wire, eff_iid = None, None, None, f"{lid}:{cid}"
            stream_wt: dict[str, Any] | None = None
            att_w0 = len(warnings)

            def _trace(st: int, ec: str, em: str, sa: str, rec: bool, u: str, sfx: str,
                hd: dict[str, str], pw: dict[str, Any], stm: bool, prid: str, ms_v: float, dst_p: str = "") -> None:
                ano = len(attempts) + 1
                uid = f"{ctx.request_id}:a{ano}" if ctx is not None and ctx.request_id else ""
                attempts.append(AttemptTrace(ano, lid, pid, mid, cid, eff_iid, dst_p, kfp, kmask, "upstream_call", "",
                    st, ec, em, sa, rec, u, sfx, dict(hd), copy.deepcopy(pw), stm, prid, ms_v, ts,
                    attempt_uid=uid, matched_window_id=wid))

            sent_before, logs_before = guard.budget.dispatches, len(attempts)
            try:
                async with guard.attempt(pid, lid):
                    with bind_attempt_log_context(len(attempts) + 1, lid, pid, cred, opts.aead_key, secrets):
                        try:
                            tr, url, hdrs, pay, up_st, dst_p, bh, eff_iid = guard.replay.prepare(prepare_attempt_wire,
                                rb=rb, cand=cand, cred=cred, endpoint_path=endpoint_path,
                                media_payload=media_payload, sc=sc, opts=opts, secrets=secrets, warnings=warnings, eff_iid=eff_iid,
                            )
                        except OutboundClientError as exc:
                            em_c = sanitize_error_message(exc, known_secrets=secrets)
                            return _fail(exc.http_status, "client_4xx", "4xx", em_c, exc.to_error_dict())
                        except OutboundLegPolicyError as exc:
                            guard.capability_failure(attempts, cand, exc, secrets, ts)
                            had_err, last_cap_err = True, exc
                            break
                        except OutboundCredentialError as exc:
                            resp, st, err_txt, rh, net_exc, eff_tx = None, 401, str(exc), {}, exc, None
                            e_url, e_hdrs, rc11, rel, ms = "", {}, False, None, 0.0
                            up_st, dst_p, pay = False, str(_f(cand.provider, "protocol")), {}
                        else:
                            guard.budget.check()
                            with sync_attempt_log_context(len(attempts) + 1, secrets):
                                resp, st, err_txt, rh, net_exc, eff_tx, e_url, e_hdrs, rc11, rel, ms = await bounded_send(
                                    send_upstream_attempt, opts.stream_recovery_budget,
                                    client, url, hdrs, pay, up_st, opts, cred_id=cid, tx=tr.tx if tr else None,
                                    base_url=str(_f(cand.provider, "base_url", "")), target_model=mid, base_headers=bh,
                                    session_id=inbound.session_id if inbound else "", sidecar=sc,
                                    history_baseline=getattr(inbound, 'responses_history', None),
                                    caps=rb.capabilities if rb else None, warnings_out=warnings,
                                    on_rc11=guard.rc11_callback(_trace, secrets, url, tr, up_st, dst_p),
                                    recovery_fn=build_recovery_request,
                                )
                        with sync_attempt_log_context(len(attempts) + 1, secrets):
                            if resp is None or not up_st:
                                guard.budget.check()
                            att_w = tuple(warnings[att_w0:])
                            if resp is not None and 200 <= st < 300:
                                if up_st:
                                    assert rel is not None and eff_tx is not None and rb is not None
                                    ok_s, out_s, st, err_txt, net_exc, err_wire, stream_wt, ms = await handle_stream_success(
                                        resp=resp, cand=cand, cred=cred, rb=rb, eff_tx=eff_tx, eff_iid=eff_iid,
                                        attempts=attempts, secrets=secrets, warnings=warnings, had_err=had_err, rc11=rc11,
                                        e_url=e_url, e_hdrs=e_hdrs, rh=rh, ms=ms, dst_p=dst_p, cid=cid, kfp=kfp,
                                        kmask=kmask, ts=ts, opts=opts, rel=rel, stream_consumer=stream_consumer, att_warnings=att_w,
                                    )
                                    if ok_s and out_s is not None:
                                        if out_s.buffered_stream and out_s.buffered_stream.live_iter is None:
                                            guard.replay.success(cid, sc)
                                        return out_s
                                    guard.budget.check()
                                    if err_wire is not None:
                                        is_non_sse = isinstance(err_wire, Mapping) and "content_type" in err_wire
                                        wcode = "upstream_non_sse" if is_non_sse else "stream_error"
                                        err_body = {"error": {"message": err_txt, "code": wcode}, "wire_shape": err_wire}
                                else:
                                    ok_ns, raw_d, bs_res, st, err_txt, net_exc, err_body = handle_non_stream_response(
                                        resp, rb, eff_tx, non_stream_translator, known_secrets=secrets)
                                    if ok_ns and raw_d is not None:
                                        guard.budget.check()
                                        guard.replay.success(cid, sc)
                                        return handle_non_stream_success(
                                            st=st, raw_d=raw_d, bs_res=bs_res, cand=cand, cred=cred, rb=rb, eff_tx=eff_tx,
                                            eff_iid=eff_iid, attempts=attempts, secrets=secrets, warnings=warnings, had_err=had_err,
                                            rc11=rc11, e_url=e_url, e_hdrs=e_hdrs, pay=pay, rh=rh, ms=ms, dst_p=dst_p, cid=cid,
                                            kfp=kfp, kmask=kmask, ts=ts, opts=opts, att_warnings=att_w)
                                    if err_body is not None:
                                        err_wire = err_body.get("wire_shape")
                                        if isinstance(net_exc, InvalidProtocolPayloadError):
                                            last_resp_err_body = err_body
                            att_w = tuple(warnings[att_w0:])
                            dec, cls, clean_err, last_st, fail_trace = handle_attempt_failure(
                                attempt_no=len(attempts) + 1, cand=cand, cid=cid, eff_iid=eff_iid, kfp=kfp, kmask=kmask,
                                ctype=ctype, gen0=cur.attempt_key_generation, cur=guard.failure_cursor(cur), script=script,
                                st=st, err_txt=err_txt, net_exc=net_exc, rh=rh, e_url=e_url, eff_tx=eff_tx,
                                e_hdrs=e_hdrs, pay=pay, up_st=up_st, ms=ms, dst_p=dst_p, ts=ts, secrets=secrets,
                                opts=opts, rc11=rc11, att_warnings=att_w, error_wire_shape=err_wire,
                                failure_ts=(time.time() if opts.now_ts is None else float(opts.now_ts)))
                            if opts.stream_recovery_budget is not None and opts.stream_recovery_budget.limit is not None:
                                err_body = {'error': {'message': clean_err, 'code': opts.stream_recovery_budget.limit.code}}
                            attempts.append(fail_trace)
                    had_err, last_cls, last_err = True, cls, clean_err
                    last_headers = {'retry-after': rh['retry-after']} if last_st == 429 and 'retry-after' in rh else {}
                    guard.budget.failed(cls.failure_kind, dec if opts.unified_stream_errors else None)
                    last_body, last_stream_wt = guard.relay_body(cls, last_st, err_body), stream_wt
                    guard.exclude(excluded_creds, dec, cls, cand, cred)
                    if last_st == 429 and not guard.budget.dispatches_left and cls.failure_kind != 'turn_limit_reached':
                        return _fail(429, 'final_error', cls.error_class, clean_err, last_body, last_headers, stream_wt)
                    if dec.directive in ("retry", "next_key"):
                        go, gate400 = guard.resend_gate(cand, opts, ts, dec.cursor, excluded_creds, attempts, tpl_name)
                        if gate400:
                            return _fail(400, "client_4xx", "turn_limit", *gate400, rh=rh, stream_wire_trace=stream_wt)
                        if not go:
                            break
                        if guard.reserve_last(dec.directive, lid, cid, selection.candidates[index+1:], opts, ts, excluded_creds):
                            break
                        await maybe_sleep_retry(dec.retry_delay_ms if dec.directive == "retry" else 0)
                        cur = dec.cursor
                        continue
                    if cls.failure_kind == "turn_limit_reached" and (
                        is_leg_stop_on_turn_limit(cand.leg) or (dec.directive == "stop" and dec.script_action == "stop")
                    ):
                        m400, b400 = build_turn_limit_400_payload(clean_err, leg_id=lid, template_name=tpl_name)
                        return _fail(400, "client_4xx", "turn_limit", m400, b400, rh=rh, stream_wire_trace=stream_wt)
                    if dec.directive == "next_leg":
                        break
                    cat = "client_4xx" if cls.is_client_4xx else "final_error"
                    return _fail(last_st, cat, cls.error_class, clean_err, last_body, rh=rh, stream_wire_trace=stream_wt)
            except ReplayBlocked as exc:
                guard.replay.skip_reason(str(exc))
                break
            except BudgetLimit as exc:
                if guard.budget.dispatches - sent_before > len(attempts) - logs_before:
                    _trace(504, 'timeout', exc.code, 'next_leg' if guard.budget.remaining() else 'stop',
                           False, '', '', {}, {}, up_st, '', guard.budget.attempt_budget * 1000, dst_p)
                    limited, limited_trace = exc, attempts[-1]
                if terminal := guard.limited(exc, _fail):
                    return terminal
                had_err = True
                break
    if limited_trace is not None and last_dispatched_attempt(attempts) is limited_trace:
        return _fail(504, 'final_error', 'timeout', limited.code)
    if had_err and last_cls is not None:
        eff_body = last_body if last_body is not None else (last_resp_err_body if not last_cls.is_client_4xx else None)
        cat_last = "client_4xx" if last_cls.is_client_4xx else "final_error"
        return _fail(last_st, cat_last, last_cls.error_class, last_err, eff_body, last_headers, last_stream_wt)
    return guard.exhausted(_fail, selection, last_cap_err, last_resp_err_body, last_err, secrets)


async def execute_upstream_request(
    inbound: InboundContext, selection: RouteSelection, *, http_client: httpx.AsyncClient | None = None,
    sidecar: SidecarStore | None = None, options: ExecutionOptions | None = None,
    stream_consumer: Callable[[OpenUpstreamStream], Awaitable[StreamConsumerResult]] | None = None,
    non_stream_translator: Callable[[dict[str, Any], ResolvedLegBridge, RequestTranslation], StreamConsumerResult] | None = None,
) -> UpstreamExecutionOutcome:
    return await _run_route(selection, inbound=inbound, endpoint_path=inbound.endpoint_path, media_payload=None,
        http_client=http_client, sidecar=sidecar, options=options, stream_consumer=stream_consumer,
        non_stream_translator=non_stream_translator)

async def execute_media_passthrough(
    endpoint_path: str, payload: Mapping[str, Any], selection: RouteSelection,
    *, http_client: httpx.AsyncClient | None = None, options: ExecutionOptions | None = None,
) -> UpstreamExecutionOutcome:
    return await _run_route(selection, inbound=None, endpoint_path=endpoint_path, media_payload=payload,
        http_client=http_client, sidecar=None, options=options, stream_consumer=None)
