"""[ATOM] L3_protocol_bridge/stream_live_sse — Live Tap Mode SSE generator with pre-byte error propagation and log flush
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: owner | Inputs: OpenUpstreamStream, InboundContext -> Outputs: AsyncIterator[bytes]
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

import anyio
import httpx
from protocol_bridge import ProtocolBridgeError, ProtocolCapabilities, SidecarStore, create_stream_translator

from app.atoms.L0_foundation.log_correlation import (
    LogCorrelationContext, RequestEventCollector, bind_log_context, get_active_secrets, get_event_collector, get_log_context,
)
from app.atoms.L1_persistence.sqlite_tx import DbPath
from app.atoms.L2_domain.cache_hit_guard import record_cache_usage
from app.atoms.L2_domain.cache_pause import CACHE_PAUSE_CODE
from app.atoms.L2_domain.error_script_engine import sanitize_error_message
from app.atoms.L2_domain.routing_selector import RouteSelection
from app.atoms.L3_protocol_bridge.bridge_diagnostics import (
    build_non_sse_stream_warning, emit_attempt_bridge_warnings, has_explicit_non_sse_content_type, redact_nested_secrets,
)
from app.atoms.L3_protocol_bridge.inbound_adapter import InboundContext
from app.atoms.L3_protocol_bridge.log_event_codec import extract_sse_error_status
from app.atoms.L3_protocol_bridge.stream_log_flusher import ShieldedLogFlusher, StreamPreByteFailure, _build_log_bundle
from app.atoms.L3_protocol_bridge.stream_post_byte_outcome import finalize_post_byte_stream_outcome
from app.atoms.L3_protocol_bridge.stream_progress import LiveProgress, observe_semantic, semantic_kinds
from app.atoms.L3_protocol_bridge.stream_recovery_budget import StagedSidecar
from app.atoms.L3_protocol_bridge.stream_precommit_shield import PreCommitSseShield
from app.atoms.L3_protocol_bridge.stream_sse_consumer import encode_sse_lines, merge_live_attempt_traces, sse_frame_separator
from app.atoms.L3_protocol_bridge.stream_terminal_error import classify_terminal_stream_error, format_terminal_sse_error
from app.atoms.L3_protocol_bridge.upstream_http_executor import OpenUpstreamStream
from app.atoms.L3_protocol_bridge.upstream_http_probe import read_bounded_bytes, split_sse_segments
from app.atoms.L3_protocol_bridge.wire_trace_recorder import record_wire_trace_event

LOGGER = logging.getLogger(__name__)
def _pre_byte_term_error(tr_obj: Any, secs: tuple[str, ...]) -> tuple[str, StreamPreByteFailure]:
    cause = {key: (tr_obj.terminal_error or {}).get(key) for key in ('code', 'type', 'status_code', 'status', 'http_status')}
    err_msg = sanitize_error_message(
        str((tr_obj.terminal_error or {}).get("message") or "Upstream SSE terminal error"), known_secrets=secs,
    )
    exc = StreamPreByteFailure(
        err_msg, error_class="stream_error",
        status_code=classify_terminal_stream_error(cause)[0] or extract_sse_error_status(tr_obj.terminal_error),
        terminal_error=redact_nested_secrets(tr_obj.terminal_error, secs),
        warnings=tuple(tr_obj.warnings), wire_trace=tr_obj.wire_trace_summary(),
    )
    return err_msg, exc

async def iter_live_sse_stream(
    open_stream: OpenUpstreamStream, *, inbound: InboundContext, selection: RouteSelection | None,
    client_caps: ProtocolCapabilities, sidecar: SidecarStore | None, db_path: DbPath | None = None,
    on_request_logged: Callable[[dict[str, Any]], Any] | None = None,
    start_mono: float = 0.0, config_version: int = 1, client: Any = None, prior_session_turns: int = 0,
    continuity: Any = None, metadata_only: bool = False,
) -> AsyncIterator[bytes]:
    rb, tx = open_stream.resolved_bridge, open_stream.effective_tx
    own_ctx = get_log_context() or LogCorrelationContext(
        request_id=inbound.request_id, session_id=inbound.session_id, turn_id=inbound.turn_id, client_id=inbound.client_id,
    )
    own_col = get_event_collector() or RequestEventCollector()
    own_secs = tuple(dict.fromkeys((*get_active_secrets(), *open_stream.known_secrets)))
    tr: Any = None
    stream_ok, err_msg, err_cls, aborted = False, "", "stream_error", False
    pending, shield = [], PreCommitSseShield(tap_mode=(rb.up_proto == inbound.src_proto) and not tx.tool_alias_map)
    staged = StagedSidecar(sidecar)
    tail_4, line_nonempty, prev_cr, ended = b"", False, False, False
    progress = LiveProgress(continuity)
    stream_t0 = time.perf_counter()
    try:
        if has_explicit_non_sse_content_type(open_stream.response.headers):
            raw_b = await read_bounded_bytes(open_stream.response, max_bytes=262144)
            warn, err_ws = build_non_sse_stream_warning(
                open_stream.response.status_code, open_stream.response.headers.get("content-type", ""),
                raw_b, dst_proto=rb.up_proto, known_secrets=open_stream.known_secrets,
            )
            raise StreamPreByteFailure(
                warn.message, error_class="stream_error", status_code=502, warnings=(warn,), error_wire_shape=err_ws
            )
        tr = create_stream_translator(
            rb.up_proto, inbound.src_proto, model_id=rb.model_id, issuer_id=open_stream.issuer_id,
            session_id=inbound.session_id, include_usage=True, sidecar=staged,
            unalias_tools=tx.tool_alias_map, capabilities=rb.capabilities, dst_capabilities=client_caps,
            verify_outbound=True,
        )
        async for raw in progress.chunks(open_stream.response.aiter_bytes()):
            segs, line_nonempty, prev_cr = split_sse_segments(raw, line_nonempty, prev_cr)
            for seg, is_blank in segs:
                frames = tr.feed_sse_bytes(seg)
                if tr.terminal_error is not None:
                    break
                pending.extend(frames)
                ended = is_blank and rb.up_proto == 'openai_responses' and tr.is_complete
                if ended:
                    break
                if is_blank and pending:
                    observe_semantic(continuity, pending)
                    if (b := shield.accept(encode_sse_lines(pending))):
                        progress.observe(b)
                        tail_4 = (tail_4 + b)[-4:]
                        yield b
                    pending.clear()
            if tr.terminal_error is not None or ended:
                break
        tail = tr.finalize()
        if tr.is_complete and tr.terminal_error is None:
            if (b := shield.flush() + encode_sse_lines((*pending, *tail))):
                progress.observe(b)
                yield b
            pending.clear()
            stream_ok = True
        elif tr.terminal_error is not None:
            err_msg, pre_exc = _pre_byte_term_error(tr, own_secs)
            if not progress.committed:
                shield.discard()
                raise pre_exc
            pending.clear()
            if (sep := sse_frame_separator(tail_4)):
                yield sep
            yield format_terminal_sse_error(
                inbound.src_proto, tr.terminal_error, known_secrets=own_secs, headers=open_stream.response.headers,
            )
        else:
            err_msg = "Upstream stream truncated before completion"
            # A dangling event/error line must not become a second downstream terminal.
            pend_b = encode_sse_lines(pending) if semantic_kinds(pending) else b""
            if not progress.committed and pend_b:
                pend_b = shield.accept(pend_b)
            if not progress.committed and not pend_b:
                shield.discard()
                raise StreamPreByteFailure(
                    err_msg, error_class="stream_error", status_code=502,
                    warnings=tuple(tr.warnings), wire_trace=tr.wire_trace_summary(),
                )
            if pend_b:
                progress.observe(pend_b)
                tail_4 = (tail_4 + pend_b)[-4:]
                yield pend_b
            pending.clear()
            if (sep := sse_frame_separator(tail_4)):
                yield sep
            yield format_terminal_sse_error(inbound.src_proto, message=err_msg, error_class="truncated", known_secrets=own_secs)
    except (httpx.TimeoutException, httpx.HTTPError, TimeoutError, OSError, ValueError, ProtocolBridgeError) as exc:
        terminal = tr.terminal_error if tr is not None else None
        err_msg = sanitize_error_message((terminal or {}).get("message") or exc, known_secrets=open_stream.known_secrets)
        err_cls = "timeout" if terminal is None and isinstance(exc, (httpx.TimeoutException, TimeoutError)) else "stream_error"
        if not progress.committed:
            shield.discard()
            if terminal is not None:
                raise _pre_byte_term_error(tr, own_secs)[1] from exc
            raise StreamPreByteFailure(
                err_msg, error_class=err_cls, status_code=504 if err_cls == "timeout" else 502,
                warnings=tuple(tr.warnings) if tr is not None else (),
                wire_trace=tr.wire_trace_summary() if tr is not None else None,
            ) from exc
        if progress.expired and terminal is None:
            continuity.deadline_hit()
        if (sep := sse_frame_separator(tail_4)):
            yield sep
        wire_cls = "invalid_request_error" if isinstance(exc, (ValueError, ProtocolBridgeError)) else "transport_error"
        yield format_terminal_sse_error(
            inbound.src_proto, terminal, message=err_msg,
            error_class=err_cls if terminal is not None or err_cls == "timeout" else wire_cls,
            known_secrets=own_secs, headers=open_stream.response.headers,
        )
    except (asyncio.CancelledError, GeneratorExit):
        if progress.committed:
            if getattr(continuity, 'cancel_source', '') == 'router_deadline':
                progress.expired, err_cls, err_msg = True, 'timeout', 'router_deadline'
            elif tr is not None and tr.is_complete and tr.terminal_error is None and not pending:
                stream_ok = True
            else:
                aborted, stream_ok, err_cls, err_msg = True, False, "client_disconnected", "Client disconnected"
        else:
            shield.discard()
        raise
    finally:
        with anyio.CancelScope(shield=True):
            try:
                await open_stream.aclose()
                if stream_ok:
                    staged.apply()
            finally:
                if progress.committed:
                    with bind_log_context(own_ctx, collector=own_col, active_secrets=own_secs):
                        now_m = time.perf_counter()
                        ms = (now_m - start_mono) * 1000.0 if start_mono else 0.0
                        base_ms = open_stream.attempts[-1].latency_ms if open_stream.attempts else 0.0
                        att_ms = base_ms + (now_m - stream_t0) * 1000.0
                        sa, ec_code, err_ws, final_st = finalize_post_byte_stream_outcome(
                            open_stream, session_id=inbound.session_id, turn_id=inbound.turn_id,
                            turn_source=inbound.turn_source, db_path=db_path, stream_ok=stream_ok, aborted=aborted,
                            err_cls="router_deadline" if progress.expired and err_cls == "timeout" else err_cls,
                            terminal_error=tr.terminal_error if tr is not None else None,
                            err_msg=err_msg, ts=time.time(), duration_s=att_ms / 1000.0,
                        )
                        if final_st == 429:
                            err_cls = "429"
                            if ec_code == CACHE_PAUSE_CODE:
                                err_msg = ec_code
                        if continuity is not None:
                            continuity.finish(final_st, "live")
                        tr_w = tuple(tr.warnings) if tr is not None else ()
                        cat = ("recovered" if open_stream.has_prior_error else "success") if stream_ok else "final_error"
                        eff_atts = merge_live_attempt_traces(
                            open_stream, tr_w, stream_ok=stream_ok, final_st=final_st, err_cls=err_cls, err_msg=err_msg,
                            ms=att_ms, script_action=sa, error_code=ec_code, error_wire_shape=err_ws,
                        )
                        emit_attempt_bridge_warnings(
                            LOGGER, eff_atts, fallback_warnings=(*open_stream.warnings, *tr_w),
                            request_id=inbound.request_id, default_leg_id=str(getattr(open_stream.leg, "id", "") or ""),
                            default_up_proto=rb.up_proto, default_model_id=rb.model_id,
                            default_stage="stream", known_secrets=open_stream.known_secrets,
                        )
                        usage = tr.get_usage() if stream_ok and tr is not None else None
                        record_cache_usage(selection, getattr(open_stream.leg, 'id', ''), usage)
                        if db_path is not None or on_request_logged is not None:
                            record_wire_trace_event(
                                src_proto=inbound.src_proto, dst_proto=rb.up_proto, is_stream=True,
                                stream_started=True, client_req_payload=inbound.original_payload,
                                upstream_req_payload=tx.payload, error_wire_shape=err_ws,
                                stream_wire_trace=tr.wire_trace_summary() if tr is not None else None,
                                outcome_category=cat, status_code=final_st, error_class="" if stream_ok else err_cls,
                                attempts=eff_atts, leg_id=str(getattr(open_stream.leg, "id", "") or ""),
                                provider_id=str(getattr(open_stream.provider, "id", "") or ""),
                                known_secrets=open_stream.known_secrets,
                            )
                            ld, ad = _build_log_bundle(
                                request_id=inbound.request_id, session_id=inbound.session_id, turn_id=inbound.turn_id,
                                client=client or {"id": inbound.client_id}, request_type=inbound.profile.request_type,
                                selection=selection, attempts=eff_atts, ok_leg=open_stream.leg,
                                ok_prov=open_stream.provider, ok_gate=open_stream.gate, ok_proto=rb.up_proto,
                                src_proto=inbound.src_proto, usage=usage,
                                outcome_category=cat, status_code=final_st, error_class="" if stream_ok else err_cls,
                                error_message=err_msg, latency_ms=ms, config_version=config_version,
                                prefix_hash=inbound.prefix_hash, user_prompt=inbound.user_prompt, metadata_only=metadata_only,
                                session_source=inbound.session_source, turn_source=inbound.turn_source,
                                trace_id=own_ctx.trace_id, known_secrets=open_stream.known_secrets,
                                prior_session_turns=prior_session_turns,
                            )
                            await ShieldedLogFlusher(
                                db_path=db_path, log_data=ld, attempts=ad, known_secrets=open_stream.known_secrets,
                                on_request_logged=on_request_logged, _best_effort=True,
                            ).flush_once()
