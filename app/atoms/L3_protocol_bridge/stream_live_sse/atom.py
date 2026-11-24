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
from dataclasses import replace
from typing import Any

import anyio
import httpx
from protocol_bridge import ProtocolBridgeError, ProtocolCapabilities, SidecarStore, create_stream_translator

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L1_persistence.sqlite_tx import DbPath
from app.atoms.L2_domain.error_script_engine import sanitize_error_message
from app.atoms.L2_domain.routing_selector import RouteSelection
from app.atoms.L3_protocol_bridge.bridge_diagnostics import (
    build_non_sse_stream_warning,
    emit_bridge_warnings,
    has_explicit_non_sse_content_type,
)
from app.atoms.L3_protocol_bridge.inbound_adapter import InboundContext
from app.atoms.L3_protocol_bridge.stream_log_flusher import (
    ShieldedLogFlusher, StreamPreByteFailure, _build_log_bundle, format_sse_error_event,
)
from app.atoms.L3_protocol_bridge.upstream_http_executor import OpenUpstreamStream
from app.atoms.L3_protocol_bridge.wire_trace_recorder import record_wire_trace_event

LOGGER = logging.getLogger(__name__)


def _clean_term(err: Any, secs: tuple[str, ...]) -> dict[str, Any]:
    return {k: redact_secrets(v, known_secrets=secs) if isinstance(v, str) else v for k, v in err.items()}


def _split_lf(raw: bytes) -> list[bytes]:
    if b"\n" not in raw:
        return [raw] if raw else []
    parts = raw.split(b"\n")
    out = [p + b"\n" for p in parts[:-1]]
    if parts[-1]:
        out.append(parts[-1])
    return out


async def iter_live_sse_stream(
    open_stream: OpenUpstreamStream,
    *,
    inbound: InboundContext,
    selection: RouteSelection | None,
    client_caps: ProtocolCapabilities,
    sidecar: SidecarStore | None,
    db_path: DbPath | None = None,
    on_request_logged: Callable[[dict[str, Any]], Any] | None = None,
    start_mono: float = 0.0,
    config_version: int = 1,
    client: Any = None,
) -> AsyncIterator[bytes]:
    rb, tx = open_stream.resolved_bridge, open_stream.effective_tx
    tr: Any = None
    bytes_yielded, stream_ok, err_msg, err_cls, pre_byte, aborted = 0, False, "", "stream_error", False, False
    pending: list[str] = []
    err_hit = False
    try:
        if has_explicit_non_sse_content_type(open_stream.response.headers):
            raw_b = await open_stream.response.aread()
            warn, err_ws = build_non_sse_stream_warning(
                open_stream.response.status_code, open_stream.response.headers.get("content-type", ""),
                raw_b, dst_proto=rb.up_proto, known_secrets=open_stream.known_secrets,
            )
            pre_byte = True
            raise StreamPreByteFailure(
                warn.message, error_class="stream_error", status_code=502, warnings=(warn,), error_wire_shape=err_ws
            )
        tr = create_stream_translator(
            rb.up_proto, inbound.src_proto, model_id=rb.model_id, issuer_id=open_stream.issuer_id,
            session_id=inbound.session_id, include_usage=True, sidecar=sidecar,
            unalias_tools=tx.tool_alias_map, capabilities=rb.capabilities, dst_capabilities=client_caps,
        )
        async for raw in open_stream.response.aiter_bytes():
            for seg in _split_lf(raw):
                frames = tr.feed_sse_bytes(seg)
                if err_hit:
                    for ln in frames:
                        b = redact_secrets(ln, known_secrets=open_stream.known_secrets).encode("utf-8")
                        bytes_yielded += len(b)
                        yield b
                    if seg.endswith(b"\n") and not seg.strip():
                        break
                    continue
                if tr.terminal_error is not None:
                    err_msg = sanitize_error_message(
                        str(tr.terminal_error.get("message") or "Upstream SSE terminal error"),
                        known_secrets=open_stream.known_secrets,
                    )
                    if bytes_yielded == 0:
                        pre_byte = True
                        raise StreamPreByteFailure(
                            err_msg,
                            error_class="stream_error",
                            status_code=502,
                            terminal_error=_clean_term(tr.terminal_error, open_stream.known_secrets),
                            warnings=tuple(tr.warnings),
                        )
                    for ln in (*pending, *frames):
                        b = redact_secrets(ln, known_secrets=open_stream.known_secrets).encode("utf-8")
                        bytes_yielded += len(b)
                        yield b
                    pending.clear()
                    err_hit = True
                    if seg.endswith(b"\n") and not seg.strip():
                        break
                    continue
                pending.extend(frames)
                if seg.endswith(b"\n") and not seg.strip() and pending:
                    for ln in pending:
                        b = ln.encode("utf-8")
                        bytes_yielded += len(b)
                        yield b
                    pending.clear()
            if err_hit:
                break
        else:
            tail = tr.finalize()
            if tr.is_complete and tr.terminal_error is None:
                for ln in (*pending, *tail):
                    b = ln.encode("utf-8")
                    bytes_yielded += len(b)
                    yield b
                pending.clear()
                stream_ok = True
            elif tr.terminal_error is not None:
                err_msg = sanitize_error_message(
                    str(tr.terminal_error.get("message") or "Upstream SSE terminal error"),
                    known_secrets=open_stream.known_secrets,
                )
                if bytes_yielded == 0:
                    pre_byte = True
                    raise StreamPreByteFailure(
                        err_msg,
                        error_class="stream_error",
                        status_code=502,
                        terminal_error=_clean_term(tr.terminal_error, open_stream.known_secrets),
                        warnings=tuple(tr.warnings),
                    )
                for ln in (*pending, *tail):
                    b = redact_secrets(ln, known_secrets=open_stream.known_secrets).encode("utf-8")
                    bytes_yielded += len(b)
                    yield b
                pending.clear()
            else:
                err_msg = "Upstream stream truncated before completion"
                if bytes_yielded == 0:
                    pre_byte = True
                    raise StreamPreByteFailure(
                        err_msg,
                        error_class="stream_error",
                        status_code=502,
                        warnings=tuple(tr.warnings),
                    )
                for ln in pending:
                    b = ln.encode("utf-8")
                    bytes_yielded += len(b)
                    yield b
                pending.clear()
                ef = format_sse_error_event(inbound.src_proto, err_msg)
                bytes_yielded += len(ef)
                yield ef
    except (httpx.TimeoutException, httpx.HTTPError, TimeoutError, OSError, ValueError, ProtocolBridgeError) as exc:
        err_msg = sanitize_error_message(exc, known_secrets=open_stream.known_secrets)
        err_cls = "timeout" if isinstance(exc, (httpx.TimeoutException, TimeoutError)) else "stream_error"
        if bytes_yielded == 0:
            pre_byte = True
            raise StreamPreByteFailure(
                err_msg, error_class=err_cls, status_code=504 if err_cls == "timeout" else 502,
                warnings=tuple(tr.warnings) if tr is not None else (),
            ) from exc
        ef = format_sse_error_event(inbound.src_proto, err_msg)
        bytes_yielded += len(ef)
        yield ef
    except (asyncio.CancelledError, GeneratorExit):
        if bytes_yielded > 0:
            aborted, stream_ok, err_cls, err_msg = True, False, "client_disconnected", "Client disconnected"
        else:
            pre_byte = True
        raise
    finally:
        with anyio.CancelScope(shield=True):
            try:
                await open_stream.aclose()
            finally:
                if not pre_byte:
                    all_w = (*open_stream.warnings, *(tuple(tr.warnings) if tr is not None else ()))
                    if all_w:
                        emit_bridge_warnings(
                            LOGGER, all_w, request_id=inbound.request_id,
                            leg_id=str(getattr(open_stream.leg, "id", "") or ""),
                            up_proto=rb.up_proto, model_id=rb.model_id,
                            stage="stream", known_secrets=open_stream.known_secrets,
                        )
                    if db_path is not None or on_request_logged is not None:
                        ms = (time.perf_counter() - start_mono) * 1000.0 if start_mono else 0.0
                        cat = ("recovered" if open_stream.has_prior_error else "success") if stream_ok else "final_error"
                        final_st = 499 if aborted else (200 if stream_ok else 502)
                        eff_atts = open_stream.attempts
                        if not stream_ok and eff_atts:
                            clean_em = sanitize_error_message(err_msg, known_secrets=open_stream.known_secrets)
                            eff_atts = (
                                *eff_atts[:-1],
                                replace(eff_atts[-1], status_code=final_st, error_class=err_cls, error_message=clean_em, latency_ms=ms),
                            )
                        record_wire_trace_event(
                            src_proto=inbound.src_proto, dst_proto=rb.up_proto, is_stream=True,
                            stream_started=bytes_yielded > 0, client_req_payload=inbound.original_payload,
                            upstream_req_payload=tx.payload,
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
                            ok_prov=open_stream.provider, ok_gate=open_stream.gate, ok_proto=rb.up_proto, src_proto=inbound.src_proto,
                            usage=tr.get_usage() if (stream_ok and tr is not None) else None, outcome_category=cat,
                            status_code=final_st, error_class="" if stream_ok else err_cls,
                            error_message=err_msg, latency_ms=ms, config_version=config_version,
                            prefix_hash=inbound.prefix_hash, user_prompt=inbound.user_prompt,
                            session_source=inbound.session_source, turn_source=inbound.turn_source,
                            known_secrets=open_stream.known_secrets,
                        )
                        flusher = ShieldedLogFlusher(
                            db_path=db_path, log_data=ld, attempts=ad,
                            known_secrets=open_stream.known_secrets,
                            on_request_logged=on_request_logged, _best_effort=True,
                        )
                        await flusher.flush_once()
