"""[ATOM] L3_protocol_bridge/stream_and_response_bridge — Unified proxy bridge entrypoint with RC07-RC12
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: owner | Inputs: endpoint_path, headers, payload, client, RoutingSnapshot -> Outputs: BridgedResponse
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any
from urllib.parse import urlsplit

import httpx
from protocol_bridge import DiagnosticWarning, InvalidProtocolPayloadError, SidecarStore, StatelessGuardError

from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, RequestEventCollector, bind_log_context, sanitize_trace_id
from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot
from app.atoms.L1_persistence.sqlite_tx import DbPath
from app.atoms.L1_persistence.turn_usage_tracker import get_turn_usage
from app.atoms.L2_domain.request_classifier import classify_request
from app.atoms.L2_domain.routing_selector import RouteSelection, SelectorNotFoundError, select_candidate_legs
from app.atoms.L3_protocol_bridge.bridge_client_pool import get_protocol_sidecar, resolve_client_capabilities
from app.atoms.L3_protocol_bridge.bridge_diagnostics import emit_attempt_bridge_warnings
from app.atoms.L3_protocol_bridge.inbound_adapter import (adapt_inbound_request, extract_user_prompt_preview,
    resolve_session_id, resolve_turn_id)
from app.atoms.L3_protocol_bridge.stream_live_sse import iter_live_sse_stream
from app.atoms.L3_protocol_bridge.stream_log_flusher import (_JSON_HDRS, _SSE_HDRS, BridgedResponse, ShieldedLogFlusher,
    StreamBridgeError, StreamPreByteFailure, _build_log_bundle, _f, _merge_hdrs, build_request_logged_sse_event,
    flush_proxy_log_sync, format_sse_error_event)
from app.atoms.L3_protocol_bridge.stream_sse_consumer import _PrimedStreamIter, consume_upstream_stream, translate_non_stream_response
from app.atoms.L3_protocol_bridge.upstream_http_executor import (AttemptTrace, ExecutionOptions, OpenUpstreamStream, StreamConcurrencyError,
    StreamConsumerResult, execute_media_passthrough, execute_upstream_request)
from app.atoms.L3_protocol_bridge.wire_trace_recorder import last_dispatched_attempt, record_wire_trace_event
LOGGER = logging.getLogger(__name__)

async def _log_bridge_error(
    *, request_id: str, client: Any, snapshot: RoutingSnapshot, eff_db: DbPath | None,
    on_request_logged: Callable[[dict[str, Any]], Any] | None, t0: float,
    st: int, cat: str, ec: str, em: str, body: dict[str, Any] | None,
    sid: str, tid: str, rt: str = "TEXT_TOOL", sel: RouteSelection | None = None,
    atts: tuple[AttemptTrace, ...] = (), pfx: str = "", up: str = "",
    secs: tuple[str, ...] = (), rh: Mapping[str, str] | None = None, warns: tuple[DiagnosticWarning, ...] = (),
    trc_id: str = "", sess_src: str = "", turn_src: str = "", src_proto: str = "",
    req_pay: Mapping[str, Any] | None = None, is_st: bool = False, err_ws: Any = None,
    stream_wt: Mapping[str, Any] | None = None, prior_session_turns: int = 0,
) -> BridgedResponse:
    if atts or warns:
        emit_attempt_bridge_warnings(
            LOGGER, atts, fallback_warnings=warns, request_id=request_id, default_stage="error", known_secrets=secs
        )
    last_a = last_dispatched_attempt(atts)
    record_wire_trace_event(
        src_proto=src_proto, dst_proto=last_a.dst_proto if last_a else "", is_stream=is_st,
        stream_started=False, client_req_payload=req_pay, error_wire_shape=err_ws, stream_wire_trace=stream_wt,
        outcome_category=cat, status_code=st, error_class=ec, attempts=atts,
        leg_id=last_a.leg_id if last_a else "", provider_id=last_a.provider_id if last_a else "", known_secrets=secs,
    )
    ld, ad = _build_log_bundle(
        request_id=request_id, session_id=sid, turn_id=tid, client=client, request_type=rt,
        selection=sel, attempts=atts, outcome_category=cat, status_code=st, error_class=ec,
        error_message=em, latency_ms=(time.perf_counter() - t0) * 1000.0,
        config_version=snapshot.version, prefix_hash=pfx, user_prompt=up, known_secrets=secs,
        trace_id=trc_id, session_source=sess_src, turn_source=turn_src, src_proto=src_proto,
        prior_session_turns=prior_session_turns,
    )
    if eff_db is not None or on_request_logged is not None:
        await ShieldedLogFlusher(eff_db, ld, ad, secs, on_request_logged).flush_once()
    return BridgedResponse(
        False, st, False, _merge_hdrs(rh, _JSON_HDRS), body, outcome_category=cat, attempts=atts,
        warnings=warns, request_id=request_id, session_id=sid, turn_id=tid, trace_id=trc_id,
    )

async def bridge_proxy_request(
    *, endpoint_path: str, headers: Mapping[str, str] | None, payload: Mapping[str, Any],
    client: Any, snapshot: RoutingSnapshot, request_id: str, db_path: DbPath | None = None,
    snapshot_store: Any = None, http_client: httpx.AsyncClient | None = None, sidecar: SidecarStore | None = None,
    on_request_logged: Callable[[dict[str, Any]], Any] | None = None,
    buffer_stream: bool = False, options: ExecutionOptions | None = None,
) -> BridgedResponse:
    t0 = time.perf_counter()
    opts = ExecutionOptions(db_path=db_path, snapshot_store=snapshot_store, inbound_headers=headers) if options is None else replace(
        options, db_path=options.db_path if options.db_path is not None else db_path,
        snapshot_store=options.snapshot_store if options.snapshot_store is not None else snapshot_store,
        inbound_headers=options.inbound_headers if options.inbound_headers is not None else headers,
    )
    eff_db = opts.db_path
    sc = sidecar if sidecar is not None else get_protocol_sidecar()
    cid = str(_f(client, "id", ""))
    path = urlsplit(str(endpoint_path or "")).path.rstrip("/") or "/"
    is_media = path in ("/v1/images/generations", "/v1/videos/generations")
    def_sid, def_tid, prior_turns = f"sess_{request_id}", f"single_{request_id}", 0
    _pmap = {"/v1/messages": "anthropic", "/v1/responses": "openai_responses"}
    src_p = _pmap.get(path, "gemini_v1beta" if "/v1beta/" in path else ("openai" if path.startswith("/v1/") else ""))
    raw_trace = next((str(v) for k, v in (headers or {}).items() if str(k).lower() == "x-trace-id"), "")
    trc_id = sanitize_trace_id(raw_trace, fallback_request_id=request_id)
    req_ctx = LogCorrelationContext(request_id=request_id, trace_id=trc_id, client_id=cid, stage="http")
    with bind_log_context(req_ctx, collector=RequestEventCollector()):
        try:
            if is_media:
                raw_m = payload.get("model")
                if raw_m is not None and not isinstance(raw_m, str):
                    raise InvalidProtocolPayloadError("'model' must be a string.", code="invalid_model", http_status=400)
                prof = classify_request(path, payload)
                sid, sess_src, pfx = resolve_session_id(headers, payload, client_id=cid)
                tid, turn_src = resolve_turn_id(headers, payload, request_id=request_id)
                inbound, src_p, c_stream, uprompt = None, "openai", False, extract_user_prompt_preview(payload)
                req_model = raw_m.strip() if isinstance(raw_m, str) else ""
            else:
                inbound = adapt_inbound_request(endpoint_path=endpoint_path, headers=headers,
                                                payload=payload, client_id=cid, request_id=request_id)
                prof, sid, tid = inbound.profile, inbound.session_id, inbound.turn_id
                sess_src, turn_src = inbound.session_source, inbound.turn_source
                pfx, src_p, c_stream, uprompt = inbound.prefix_hash, inbound.src_proto, inbound.client_stream, inbound.user_prompt
                req_model = inbound.model
            tu = get_turn_usage(
                eff_db, sid, tid, turn_source=turn_src, session_source=inbound.session_source if inbound else "",
                history_turns=inbound.history_model_turns if inbound else 0, now=opts.now_ts,
            )
            prior_turns = tu.session_prior_turns
            sel = select_candidate_legs(snapshot, prof, client_id=cid, requested_model=req_model, turn_usage=tu)
        except (StatelessGuardError, InvalidProtocolPayloadError) as exc:
            return await _log_bridge_error(
                request_id=request_id, client=client, snapshot=snapshot, eff_db=eff_db, on_request_logged=on_request_logged,
                t0=t0, st=exc.http_status, cat="client_4xx", ec="4xx", em=str(exc), body=exc.to_error_dict(),
                sid=def_sid, tid=def_tid, trc_id=trc_id, src_proto=src_p, req_pay=payload,
            )
        except SelectorNotFoundError as exc:
            return await _log_bridge_error(
                request_id=request_id, client=client, snapshot=snapshot, eff_db=eff_db, on_request_logged=on_request_logged,
                t0=t0, st=422, cat="unassigned_type", ec="4xx", em=str(exc), sid=sid, tid=tid, rt=prof.request_type,
                body={"error": {"message": str(exc), "code": "unassigned_type"}}, pfx=pfx, up=uprompt, trc_id=trc_id,
                sess_src=sess_src, turn_src=turn_src, src_proto=src_p, req_pay=payload, is_st=bool(c_stream),
                prior_session_turns=prior_turns,
            )
        with bind_log_context(session_id=sid, turn_id=tid):
            from app.atoms.L3_protocol_bridge.stream_recovery_budget import resolve_stream_recovery
            recovery = resolve_stream_recovery(replace(opts, session_id=sid, turn_id=tid, turn_source=turn_src), cid, sel, c_stream)
            buffer_stream = buffer_stream or recovery is not None
            ccaps = resolve_client_capabilities(src_p)
            async def _buf(os_obj: OpenUpstreamStream) -> StreamConsumerResult:
                return await consume_upstream_stream(
                    os_obj, src_proto=src_p, session_id=sid, sidecar=sc, client_caps=ccaps, bridge_to_json=not c_stream, recovery=recovery
                )
            async def _prime_live(os_obj: OpenUpstreamStream) -> StreamConsumerResult:
                gen = iter_live_sse_stream(
                    os_obj, inbound=inbound, selection=sel, client_caps=ccaps, sidecar=sc,  # type: ignore[arg-type]
                    db_path=eff_db, on_request_logged=on_request_logged, start_mono=t0,
                    config_version=snapshot.version, client=client, prior_session_turns=prior_turns,
                )
                try:
                    first = await gen.__anext__()
                except StopAsyncIteration:
                    return StreamConsumerResult(True, 200, live_iter=_PrimedStreamIter(None, None))
                except StreamPreByteFailure as exc:
                    return StreamConsumerResult(False, exc.status_code, error_message=str(exc), warnings=exc.warnings,
                        error_wire_shape=exc.error_wire_shape, error_class=exc.error_class,
                        terminal_error=exc.terminal_error, wire_trace=exc.wire_trace)
                return StreamConsumerResult(True, 200, live_iter=_PrimedStreamIter(first, gen))
            def _non_stream(raw_d: dict[str, Any], rb: Any, eff_tx: Any) -> StreamConsumerResult:
                body, usage, tw = translate_non_stream_response(
                    raw_d, up_proto=rb.up_proto, src_proto=src_p, target_model=rb.model_id,
                    issuer_id=eff_tx.issuer_id, session_id=sid, sidecar=sc,
                    unalias_tools=eff_tx.tool_alias_map, dst_caps=rb.capabilities, client_caps=ccaps,
                )
                return StreamConsumerResult(True, 200, body=body, usage=usage, warnings=tuple(tw))

            opts = replace(opts, session_id=sid, turn_id=tid, turn_source=turn_src, stream_recovery_budget=recovery)
            try:
                if is_media:
                    out = await execute_media_passthrough(path, payload, sel, http_client=http_client, options=opts)
                else:
                    assert inbound is not None
                    consumer = _buf if (buffer_stream or not c_stream) else _prime_live
                    out = await execute_upstream_request(inbound, sel, http_client=http_client, sidecar=sc, options=opts,
                        stream_consumer=consumer, non_stream_translator=_non_stream)
            except StreamConcurrencyError as exc:
                return await _log_bridge_error(
                    request_id=request_id, client=client, snapshot=snapshot, eff_db=eff_db, on_request_logged=on_request_logged,
                    t0=t0, st=503, cat="final_error", ec="5xx", em=str(exc), body={"error": {"message": str(exc), "code": exc.code}},
                    sid=sid, tid=tid, rt=prof.request_type, sel=sel, pfx=pfx, up=uprompt, trc_id=trc_id, sess_src=sess_src,
                    turn_src=turn_src, src_proto=src_p, req_pay=payload, is_st=bool(c_stream), prior_session_turns=prior_turns,
                )

            if not out.ok:
                return await _log_bridge_error(
                    request_id=request_id, client=client, snapshot=snapshot, eff_db=eff_db, on_request_logged=on_request_logged,
                    t0=t0, st=out.status_code, cat=out.outcome_category, ec=out.final_error_class, em=out.final_error_message,
                    body=out.error_body, sid=sid, tid=tid, rt=prof.request_type, sel=sel, atts=out.attempts, pfx=pfx, up=uprompt,
                    secs=out.known_secrets, rh=out.response_headers, warns=out.warnings, trc_id=trc_id, sess_src=sess_src,
                    turn_src=turn_src, src_proto=src_p, req_pay=payload, is_st=bool(c_stream),
                    err_ws=out.error_wire_shape, stream_wt=out.stream_wire_trace, prior_session_turns=prior_turns,
                )
            if out.buffered_stream is not None and out.buffered_stream.live_iter is not None:
                return BridgedResponse(
                    True, 200, True, _merge_hdrs(out.response_headers, _SSE_HDRS), stream_iter=out.buffered_stream.live_iter,
                    outcome_category=out.outcome_category, attempts=out.attempts, warnings=out.warnings,
                    request_id=request_id, session_id=sid, turn_id=tid, trace_id=trc_id,
                )
            tw_extra: tuple[DiagnosticWarning, ...] = ()
            if out.buffered_stream is not None:
                bs = out.buffered_stream
                usage, body, chunks, warns = bs.usage, bs.body, bs.chunks, out.warnings
            elif is_media:
                usage, body, chunks, warns = None, out.raw_json, (), out.warnings
            else:
                assert out.resolved_bridge is not None and out.effective_tx is not None and out.raw_json is not None
                body, usage, tw = translate_non_stream_response(
                    out.raw_json, up_proto=out.resolved_bridge.up_proto, src_proto=src_p, target_model=out.resolved_bridge.model_id,
                    issuer_id=out.effective_tx.issuer_id, session_id=sid, sidecar=sc, unalias_tools=out.effective_tx.tool_alias_map,
                    dst_caps=out.resolved_bridge.capabilities, client_caps=ccaps,
                )
                tw_extra, chunks, warns = tuple(tw), (), (*out.warnings, *tw)
            up_p = out.resolved_bridge.up_proto if out.resolved_bridge else "openai"
            if out.attempts or warns:
                emit_attempt_bridge_warnings(
                    LOGGER, out.attempts, fallback_warnings=warns, extra_last_warnings=tw_extra,
                    request_id=request_id, default_leg_id=str(_f(out.leg, "id", "")), default_up_proto=up_p,
                    default_model_id=out.resolved_bridge.model_id if out.resolved_bridge else "",
                    default_stage="stream" if c_stream else "response", known_secrets=out.known_secrets,
                )
            eff_att = last_dispatched_attempt(out.attempts)
            was_st = bool(eff_att.stream) if eff_att is not None else False
            record_wire_trace_event(
                src_proto=src_p, dst_proto=up_p, is_stream=bool(was_st or c_stream),
                stream_started=was_st, client_req_payload=None if is_media else payload,
                upstream_req_payload=out.effective_tx.payload if out.effective_tx else None,
                upstream_res_payload=None if is_media else out.raw_json, client_res_payload=None if is_media else body,
                stream_wire_trace=out.buffered_stream.wire_trace if (was_st and out.buffered_stream) else None,
                outcome_category=out.outcome_category, status_code=200, attempts=out.attempts,
                leg_id=str(_f(out.leg, "id", "") or (eff_att.leg_id if eff_att else "")),
                provider_id=str(_f(out.provider, "id", "") or (eff_att.provider_id if eff_att else "")),
                known_secrets=out.known_secrets,
            )
            ld, ad = _build_log_bundle(
                request_id=request_id, session_id=sid, turn_id=tid, client=client, request_type=prof.request_type,
                selection=sel, attempts=out.attempts, ok_leg=out.leg, ok_prov=out.provider, ok_gate=out.gate, ok_proto=up_p,
                usage=usage, outcome_category=out.outcome_category, status_code=200, latency_ms=(time.perf_counter() - t0) * 1000.0,
                config_version=snapshot.version, prefix_hash=pfx, user_prompt=uprompt, known_secrets=out.known_secrets,
                trace_id=trc_id, session_source=sess_src, turn_source=turn_src, src_proto=src_p, prior_session_turns=prior_turns,
            )
            if eff_db is not None or on_request_logged is not None:
                await ShieldedLogFlusher(eff_db, ld, ad, out.known_secrets, on_request_logged).flush_once()
            hdrs = _merge_hdrs(out.response_headers, _SSE_HDRS if (buffer_stream and c_stream) else _JSON_HDRS)
            return BridgedResponse(
                True, 200, bool(buffer_stream and c_stream), hdrs, body=body, chunks=chunks, usage=usage,
                outcome_category=out.outcome_category, attempts=out.attempts, warnings=warns, request_id=request_id,
                session_id=sid, turn_id=tid, trace_id=trc_id,
            )
