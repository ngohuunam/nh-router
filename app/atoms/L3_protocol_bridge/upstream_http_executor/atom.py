"""[ATOM] L3_protocol_bridge/upstream_http_executor — Failover route execution loop and media passthrough
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: owner | Inputs: InboundContext, RouteSelection, httpx.AsyncClient, SidecarStore -> Outputs: UpstreamExecutionOutcome
"""
from __future__ import annotations

import copy
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import is_dataclass, replace
from types import SimpleNamespace
from typing import Any

import httpx
from protocol_bridge import (CapabilityViolationError, DiagnosticWarning, InvalidProtocolPayloadError,
    RequestTranslation, SidecarStore, build_recovery_request)

from app.atoms.L2_domain.capability_and_gate import is_paused_gate_reason
from app.atoms.L2_domain.error_script_engine import (MAX_TOTAL_ATTEMPTS, PRESET_SCRIPTS, ErrorScriptCursor,
    FailureClassification, sanitize_error_message)
from app.atoms.L2_domain.routing_selector import RouteSelection
from app.atoms.L2_domain.turn_limit_policy import (build_turn_limit_400_payload,
    classify_turn_limit_gate_reason, is_leg_stop_on_turn_limit, resolve_reactive_exhaust_target)
from app.atoms.L3_protocol_bridge.bridge_client_pool import (ResolvedLegBridge, get_async_http_client,
    get_protocol_sidecar, resolve_leg_capabilities)
from app.atoms.L0_foundation.log_correlation import get_log_context, record_context_event
from app.atoms.L3_protocol_bridge.inbound_adapter import InboundContext
from app.atoms.L3_protocol_bridge.outbound_translator import (OutboundClientError, OutboundCredentialError,
    OutboundLegPolicyError, PinnedOutboundTarget, build_pinned_request_args, prepare_pinned_target)
from app.atoms.L3_protocol_bridge.upstream_attempt_io import (bind_attempt_log_context, check_cand_turn_gate,
    filter_cand_turn_creds, handle_non_stream_response, prepare_attempt_wire, resolve_turn_opts, sync_attempt_log_context)
from app.atoms.L3_protocol_bridge.upstream_exec_types import (AttemptTrace, ExecutionOptions, OpenUpstreamStream,
    StreamConcurrencyError, StreamConsumerResult, UpstreamExecutionOutcome, _cid, _f, acquire_stream_slot,
    get_active_stream_count, reset_stream_semaphores)
from app.atoms.L3_protocol_bridge.upstream_http_probe import probe_http_get_json, probe_target_http, send_upstream_attempt
from app.atoms.L3_protocol_bridge.stream_recovery_budget import bounded_send, prepare_bounded_wire
from app.atoms.L3_protocol_bridge.upstream_stream_outcome import (
    handle_attempt_failure, handle_non_stream_success, handle_stream_success, maybe_sleep_retry)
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
    total_att, had_err, last_st, last_err = 0, False, 502, ""
    last_cls, last_body, last_cap_err = None, None, None
    any_leg_dispatched, last_resp_err_body, last_stream_wt = False, None, None
    excluded_creds: set[str] = set()

    def _fail(st: int, cat: str, ec: str, em: str, body: dict[str, Any] | None = None,
              rh: dict[str, str] | None = None, stream_wire_trace: dict[str, Any] | None = None) -> UpstreamExecutionOutcome:
        err_ws = body.get("wire_shape") if isinstance(body, Mapping) else None
        return UpstreamExecutionOutcome(False, st, cat, ec, em, body or {"error": {"message": em, "type": ec}}, rh or {},
            attempts=tuple(attempts), known_secrets=tuple(secrets), warnings=tuple(warnings),
            error_wire_shape=err_ws, stream_wire_trace=stream_wire_trace)

    ctx = get_log_context()
    tpl_name = str(_f(selection.template, "name", ""))
    for cand in selection.candidates:
        lid, pid, mid = str(_f(cand.leg, "id", "")), str(_f(cand.provider, "id", "")), str(_f(cand.leg, "model_id", ""))
        wid = str(cand.gate.matched_window_id or "")
        tl_ok, tl_msg = check_cand_turn_gate(cand, opts, ts) if cand.gate.allowed else (True, "")
        usable_creds = (
            tuple(c for c in filter_cand_turn_creds(cand, opts, ts) if _cid(c) not in excluded_creds)
            if (cand.gate.allowed and tl_ok) else ()
        )
        if not cand.gate.allowed or not tl_ok or cand.provider is None or not usable_creds:
            if not cand.gate.allowed and is_paused_gate_reason(cand.gate.reason):
                continue
            reason = tl_msg if not tl_ok else (cand.gate.reason if not cand.gate.allowed else "No usable credentials")
            ano = len(attempts) + 1
            uid = f"{ctx.request_id}:a{ano}" if ctx is not None and ctx.request_id else ""
            attempts.append(AttemptTrace(ano, lid, pid, mid, attempt_kind="gate_blocked", gate_reason=reason,
                timestamp=ts, attempt_uid=uid, matched_window_id=wid))
            if is_leg_stop_on_turn_limit(cand.leg) and (not tl_ok or classify_turn_limit_gate_reason(reason)):
                m400, b400 = build_turn_limit_400_payload(reason, leg_id=lid, template_name=tpl_name)
                return _fail(400, "client_4xx", "turn_limit", m400, b400)
            continue
        if len(usable_creds) < len(cand.credentials):
            cand = replace(cand, credentials=usable_creds) if is_dataclass(cand) else SimpleNamespace(
                leg=cand.leg, provider=cand.provider, gate=cand.gate, credentials=usable_creds,
                hook_ua_mode=_f(cand, "hook_ua_mode"), hook_user_agent=_f(cand, "hook_user_agent"),
                hook_headers=_f(cand, "hook_headers", {}), hook_ids=_f(cand, "hook_ids", ()))
        if total_att >= MAX_TOTAL_ATTEMPTS:
            break
        try:
            rb = resolve_leg_capabilities(cand.provider, cand.leg, strict_config=False) if inbound is not None else None
        except CapabilityViolationError as exc:
            last_cap_err, had_err = OutboundLegPolicyError(exc), True
            em = sanitize_error_message(last_cap_err, known_secrets=secrets)
            ano = len(attempts) + 1
            uid = f"{ctx.request_id}:a{ano}" if ctx is not None and ctx.request_id else ""
            attempts.append(AttemptTrace(ano, lid, pid, mid, dst_proto=str(_f(cand.provider, "protocol", "")),
                attempt_kind="upstream_call", error_class="4xx", error_message=em, script_action="next_leg",
                timestamp=ts, attempt_uid=uid, matched_window_id=wid))
            continue
        c0 = cand.credentials[0]
        c0_id, gen0 = _cid(c0), int(_f(c0, "key_generation") or _f(cand.leg, "key_generation") or 1)
        cur = ErrorScriptCursor(lid, c0_id, gen0, (c0_id,), 0, 0, total_att)
        script = _f(cand.leg, "error_script") or PRESET_SCRIPTS.get(str(_f(cand.leg, "error_script_preset") or "standard"))
        while cur.total_attempts < MAX_TOTAL_ATTEMPTS:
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

            with bind_attempt_log_context(len(attempts) + 1, lid, pid, cred, opts.aead_key, secrets):
                try:
                    tr, url, hdrs, pay, up_st, dst_p, bh, eff_iid = prepare_bounded_wire(prepare_attempt_wire,
                        inbound=inbound, rb=rb, cand=cand, cred=cred, endpoint_path=endpoint_path,
                        media_payload=media_payload, sc=sc, opts=opts, secrets=secrets, warnings=warnings, eff_iid=eff_iid,
                    )
                except OutboundClientError as exc:
                    em_c = sanitize_error_message(exc, known_secrets=secrets)
                    return _fail(exc.http_status, "client_4xx", "4xx", em_c, exc.to_error_dict())
                except OutboundLegPolicyError as exc:
                    em = sanitize_error_message(exc, known_secrets=secrets)
                    _trace(0, "4xx", em, "next_leg", False, "", "", {}, {}, False, "", 0.0, str(_f(cand.provider, "protocol")))
                    had_err, last_cap_err = True, exc
                    break
                except OutboundCredentialError as exc:
                    resp, st, err_txt, rh, net_exc, eff_tx = None, 401, str(exc), {}, exc, None
                    e_url, e_hdrs, rc11, rel, ms = "", {}, False, None, 0.0
                    up_st, dst_p, pay = False, str(_f(cand.provider, "protocol")), {}
                else:
                    def _rec_400(s4: int, eb: str, hd: dict[str, str], pw: dict[str, Any], ms4: float) -> None:
                        em4 = sanitize_error_message(eb, known_secrets=secrets)
                        _trace(s4, "4xx", em4, "rc11_retry", False, url, tr.tx.action_suffix if tr else "", hd, pw, up_st, "", ms4, dst_p)
                        record_context_event({"severity": "INFO", "category": "recovery", "event_code": "NH_RC11_RECOVERY_APPLIED",
                            "source": "upstream_http_executor", "leg_id": lid, "provider_id": pid,
                            "message_redacted": "RC11 400 recovery retry triggered"})

                    any_leg_dispatched = True
                    with sync_attempt_log_context(len(attempts) + 1, secrets):
                        resp, st, err_txt, rh, net_exc, eff_tx, e_url, e_hdrs, rc11, rel, ms = await bounded_send(
                            send_upstream_attempt, opts.stream_recovery_budget,
                            client, url, hdrs, pay, up_st, opts, tx=tr.tx if tr else None,
                            base_url=str(_f(cand.provider, "base_url", "")), target_model=mid, base_headers=bh,
                            session_id=inbound.session_id if inbound else "", sidecar=sc,
                            caps=rb.capabilities if rb else None, warnings_out=warnings,
                            on_rc11=_rec_400, recovery_fn=build_recovery_request,
                        )
                with sync_attempt_log_context(len(attempts) + 1, secrets):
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
                                return out_s
                            if err_wire is not None:
                                is_non_sse = isinstance(err_wire, Mapping) and "content_type" in err_wire
                                wcode = "upstream_non_sse" if is_non_sse else "stream_error"
                                err_body = {"error": {"message": err_txt, "code": wcode}, "wire_shape": err_wire}
                        else:
                            ok_ns, raw_d, bs_res, st, err_txt, net_exc, err_body = handle_non_stream_response(
                                resp, rb, eff_tx, non_stream_translator, known_secrets=secrets)
                            if ok_ns and raw_d is not None:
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
                        ctype=ctype, gen0=cur.attempt_key_generation, cur=cur, script=script, st=st, err_txt=err_txt,
                        net_exc=net_exc, rh=rh, e_url=e_url, eff_tx=eff_tx, e_hdrs=e_hdrs, pay=pay, up_st=up_st,
                        ms=ms, dst_p=dst_p, ts=ts, secrets=secrets, opts=opts, rc11=rc11, att_warnings=att_w,
                        error_wire_shape=err_wire)
                    if opts.stream_recovery_budget is not None and opts.stream_recovery_budget.limit is not None:
                        err_body = {'error': {'message': clean_err, 'code': opts.stream_recovery_budget.limit.code}}
                    attempts.append(fail_trace)
            total_att, had_err, last_cls, last_err = dec.cursor.total_attempts, True, cls, clean_err
            last_body, last_stream_wt = err_body, stream_wt
            for mut in dec.mutations:
                if mut.applied and mut.target_status in ("dead", "cooldown", "reauth_required", "disabled"):
                    excluded_creds.add(mut.cred_id)
            if (cls.failure_kind == "turn_limit_reached"
                    and resolve_reactive_exhaust_target(cand.provider, cand.leg, cred)[0] == "credential"):
                excluded_creds.add(cid)
            if dec.directive in ("retry", "next_key"):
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
            return _fail(last_st, cat, cls.error_class, clean_err, err_body, rh=rh, stream_wire_trace=stream_wt)
    if had_err and last_cls is not None:
        eff_body = last_body if last_body is not None else (last_resp_err_body if not last_cls.is_client_4xx else None)
        cat_last = "client_4xx" if last_cls.is_client_4xx else "final_error"
        return _fail(last_st, cat_last, last_cls.error_class, last_err, eff_body, stream_wire_trace=last_stream_wt)
    if not any_leg_dispatched and last_cap_err is not None:
        em = sanitize_error_message(last_cap_err, known_secrets=secrets)
        return _fail(last_cap_err.http_status, "client_4xx", "4xx", em, last_cap_err.to_error_dict())
    if last_resp_err_body is not None:
        return _fail(502, "final_error", "5xx", last_err or "Upstream protocol payload invalid", last_resp_err_body)
    msg = selection.reason or "All candidate legs blocked"
    return _fail(503, "gate_blocked_all", "503", msg, {"error": {"message": msg, "code": "gate_blocked_all"}})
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
