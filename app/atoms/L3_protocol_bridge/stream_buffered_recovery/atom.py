"""[ATOM] L3_protocol_bridge/stream_buffered_recovery — Consume complete SSE with isolated sidecar and optional total budgets
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: OpenUpstreamStream, recovery budget -> Outputs: StreamConsumerResult
"""
from __future__ import annotations

from typing import Any

import anyio
import httpx
from protocol_bridge import ProtocolBridgeError, create_stream_translator, ir_to_response

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L2_domain.error_script_engine import sanitize_error_message
from app.atoms.L2_domain.session_continuity import RequestBudget
from app.atoms.L3_protocol_bridge.bridge_diagnostics import (
    build_non_sse_stream_warning, has_explicit_non_sse_content_type, redact_nested_secrets,
)
from app.atoms.L3_protocol_bridge.log_event_codec import extract_sse_error_status
from app.atoms.L3_protocol_bridge.stream_recovery_budget import StagedSidecar, StreamBuffer, StreamRecoveryBudget, StreamRecoveryLimit
from app.atoms.L3_protocol_bridge.stream_terminal_error import classify_terminal_stream_error
from app.atoms.L3_protocol_bridge.stream_progress import observe_semantic
from app.atoms.L3_protocol_bridge.upstream_exec_types import OpenUpstreamStream, StreamConsumerResult
from app.atoms.L3_protocol_bridge.upstream_http_probe import read_bounded_bytes


async def consume_upstream_stream(
    open_stream: OpenUpstreamStream, *, src_proto: Any, session_id: str,
    sidecar: Any, client_caps: Any, bridge_to_json: bool,
    recovery: StreamBuffer | None = None, continuity: RequestBudget | None = None,
) -> StreamConsumerResult:
    rb, tx = open_stream.resolved_bridge, open_stream.effective_tx
    legacy = recovery if isinstance(recovery, StreamRecoveryBudget) else None
    staged = StagedSidecar(sidecar)
    tr: Any = None
    out_chunks: list[bytes] = []

    def append(lines: Any) -> None:
        observe_semantic(continuity, lines)
        for line in lines:
            chunk = line.encode('utf-8')
            if recovery is not None:
                recovery.add_output(len(chunk))
            out_chunks.append(chunk)

    def terminal_failure() -> StreamConsumerResult:
        error = redact_nested_secrets(tr.terminal_error, open_stream.known_secrets)
        status = classify_terminal_stream_error(error)[0] or extract_sse_error_status(error)
        return StreamConsumerResult(False, status,
            error_message=redact_secrets(str(error.get('message') or 'Upstream stream failed'),
                known_secrets=open_stream.known_secrets), warnings=tuple(tr.warnings),
            wire_trace=tr.wire_trace_summary(), error_class='stream_error', terminal_error=error)

    async def consume() -> StreamConsumerResult:
        nonlocal tr
        if has_explicit_non_sse_content_type(open_stream.response.headers):
            raw_b = await read_bounded_bytes(open_stream.response, max_bytes=262144,
                on_chunk=recovery.add_upstream if recovery is not None else None)
            warn, err_ws = build_non_sse_stream_warning(
                open_stream.response.status_code, open_stream.response.headers.get('content-type', ''),
                raw_b, dst_proto=rb.up_proto, known_secrets=open_stream.known_secrets,
            )
            return StreamConsumerResult(False, 502, error_message=warn.message, warnings=(warn,),
                error_wire_shape=err_ws, error_class='stream_error')
        tr = create_stream_translator(
            rb.up_proto, src_proto, model_id=rb.model_id, issuer_id=open_stream.issuer_id,
            session_id=session_id, include_usage=True, sidecar=staged, unalias_tools=tx.tool_alias_map,
            capabilities=rb.capabilities, dst_capabilities=client_caps, verify_outbound=True,
        )
        async for raw in open_stream.response.aiter_bytes():
            if continuity is not None:
                continuity.upstream_byte()
                continuity.check()
            if recovery is not None:
                recovery.add_upstream(len(raw))
            append(tr.feed_sse_bytes(raw))
            if tr.terminal_error is not None:
                break
        tail = tr.finalize()
        w_trace = tr.wire_trace_summary()
        if tr.terminal_error is not None:
            return terminal_failure()
        if not tr.is_complete:
            return StreamConsumerResult(False, 502, error_message='Upstream stream incomplete', warnings=tuple(tr.warnings),
                wire_trace=w_trace, error_class='stream_error')
        append(tail)
        usage = tr.get_usage()
        body = ir_to_response(
            tr.get_canonical_response(), src_proto, usage=usage, model_id=rb.model_id,
            issuer_id=open_stream.issuer_id, session_id=session_id, sidecar=staged, capabilities=client_caps,
        ) if bridge_to_json else None
        return StreamConsumerResult(True, 200, body=body, chunks=tuple(out_chunks), usage=usage,
            warnings=tuple(tr.warnings), wire_trace=w_trace)

    try:
        if legacy is None:
            result = await consume()
        else:
            with anyio.fail_after(legacy.remaining()):
                result = await consume()
        # Closing is part of validation: even a late close failure must not commit staged crypto state.
        if legacy is None:
            with anyio.CancelScope(shield=True):
                await open_stream.aclose()
        else:
            with anyio.fail_after(legacy.remaining(), shield=True):
                await open_stream.aclose()
        if result.ok:
            if recovery is not None:
                recovery.check()
            if continuity is not None:
                continuity.check()
            staged.apply()
            if recovery is not None:
                recovery.client_bytes = sum(map(len, result.chunks))
        return result
    except (StreamRecoveryLimit, httpx.TimeoutException, TimeoutError) as exc:
        if tr is not None and tr.terminal_error is not None:
            return terminal_failure()
        if isinstance(exc, StreamRecoveryLimit) or (legacy is not None and isinstance(exc, TimeoutError)):
            err = exc if isinstance(exc, StreamRecoveryLimit) else StreamRecoveryLimit('time')
            if recovery is not None:
                recovery.limit = err
            return StreamConsumerResult(False, 504 if err.code == 'buffer_time_limit' else 502,
                error_message=str(err), error_class='stream_error', terminal_error={'code': err.code, 'message': str(err)},
                warnings=tuple(tr.warnings) if tr is not None else (),
                wire_trace=tr.wire_trace_summary() if tr is not None else None)
        return StreamConsumerResult(False, 504,
            error_message=sanitize_error_message(exc, known_secrets=open_stream.known_secrets),
            warnings=tuple(tr.warnings) if tr is not None else (),
            wire_trace=tr.wire_trace_summary() if tr is not None else None, error_class='timeout')
    except (httpx.HTTPError, OSError, ValueError, ProtocolBridgeError) as exc:
        if tr is not None and tr.terminal_error is not None:
            return terminal_failure()
        return StreamConsumerResult(False, 502,
            error_message=sanitize_error_message(exc, known_secrets=open_stream.known_secrets),
            warnings=tuple(tr.warnings) if tr is not None else (),
            wire_trace=tr.wire_trace_summary() if tr is not None else None, error_class='stream_error',
            terminal_error={'code': 'invalid_payload' if isinstance(exc, (ValueError, ProtocolBridgeError))
                else 'server_error', 'message': sanitize_error_message(exc, known_secrets=open_stream.known_secrets)})
    finally:
        with anyio.move_on_after(1.0, shield=True):
            await open_stream.aclose()
