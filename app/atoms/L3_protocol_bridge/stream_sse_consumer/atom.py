"""[ATOM] L3_protocol_bridge/stream_sse_consumer — Non-stream response translation and buffered SSE consumer
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: owner | Inputs: raw_body or OpenUpstreamStream -> Outputs: translated dict/usage or StreamConsumerResult
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import anyio
import httpx
from protocol_bridge import (
    CanonicalUsage,
    DiagnosticWarning,
    ProtocolBridgeError,
    ProtocolCapabilities,
    SidecarStore,
    create_stream_translator,
    extract_canonical_usage,
    ir_to_response,
    translate_response,
)
from protocol_bridge.types import ProtocolName

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.log_correlation import (
    bind_log_context,
    get_active_secrets,
    get_event_collector,
    get_log_context,
)
from app.atoms.L2_domain.error_script_engine import sanitize_error_message
from app.atoms.L3_protocol_bridge.bridge_diagnostics import build_non_sse_stream_warning, has_explicit_non_sse_content_type
from app.atoms.L3_protocol_bridge.upstream_http_executor import OpenUpstreamStream, StreamConsumerResult


class _PrimedStreamIter:
    def __init__(self, first: bytes | None, inner: Any) -> None:
        self._first = first
        self._inner = inner
        self._has_first = first is not None
        self._closed = inner is None
        self._ctx = get_log_context()
        self._collector = get_event_collector()
        self._secrets = get_active_secrets()

    def __aiter__(self) -> _PrimedStreamIter:
        return self

    async def __anext__(self) -> bytes:
        if self._closed:
            raise StopAsyncIteration
        if self._has_first:
            self._has_first = False
            assert self._first is not None
            return self._first
        try:
            with bind_log_context(self._ctx, collector=self._collector, active_secrets=self._secrets):
                return await self._inner.__anext__()
        except StopAsyncIteration:
            self._closed = True
            raise
        except BaseException:
            await self.aclose()
            raise

    async def aclose(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._inner is not None and callable(fn := getattr(self._inner, "aclose", None)):
            with anyio.CancelScope(shield=True):
                await fn()


def translate_non_stream_response(
    raw_body: Mapping[str, Any],
    *,
    up_proto: ProtocolName,
    src_proto: ProtocolName,
    target_model: str,
    issuer_id: str,
    session_id: str,
    sidecar: SidecarStore | None,
    unalias_tools: Mapping[str, str] | None,
    dst_caps: ProtocolCapabilities,
    client_caps: ProtocolCapabilities,
) -> tuple[dict[str, Any], CanonicalUsage, list[DiagnosticWarning]]:
    warns: list[DiagnosticWarning] = []
    out = translate_response(
        raw_body,
        up_proto,
        src_proto,
        model_id=target_model,
        issuer_id=issuer_id,
        session_id=session_id,
        sidecar=sidecar,
        unalias_tools=unalias_tools,
        capabilities=dst_caps,
        dst_capabilities=client_caps,
        warnings=warns,
    )
    return out, extract_canonical_usage(raw_body, up_proto), warns


async def consume_upstream_stream(
    open_stream: OpenUpstreamStream,
    *,
    src_proto: ProtocolName,
    session_id: str,
    sidecar: SidecarStore | None,
    client_caps: ProtocolCapabilities,
    bridge_to_json: bool,
) -> StreamConsumerResult:
    rb, tx = open_stream.resolved_bridge, open_stream.effective_tx
    tr: Any = None
    out_chunks: list[bytes] = []
    try:
        if has_explicit_non_sse_content_type(open_stream.response.headers):
            raw_b = await open_stream.response.aread()
            warn, err_ws = build_non_sse_stream_warning(
                open_stream.response.status_code,
                open_stream.response.headers.get("content-type", ""),
                raw_b,
                dst_proto=rb.up_proto,
                known_secrets=open_stream.known_secrets,
            )
            return StreamConsumerResult(
                False, 502, error_message=warn.message, warnings=(warn,), error_wire_shape=err_ws
            )
        tr = create_stream_translator(
            rb.up_proto,
            src_proto,
            model_id=rb.model_id,
            issuer_id=open_stream.issuer_id,
            session_id=session_id,
            include_usage=True,
            sidecar=sidecar,
            unalias_tools=tx.tool_alias_map,
            capabilities=rb.capabilities,
            dst_capabilities=client_caps,
        )
        async for raw in open_stream.response.aiter_bytes():
            out_chunks.extend(ln.encode("utf-8") for ln in tr.feed_sse_bytes(raw))
        tail = tr.finalize()
        w_trace = tr.wire_trace_summary()
        if not tr.is_complete or tr.terminal_error is not None:
            raw_msg = str((tr.terminal_error or {}).get("message") or "Upstream stream incomplete")
            msg = redact_secrets(raw_msg, known_secrets=open_stream.known_secrets)
            return StreamConsumerResult(False, 502, error_message=msg, warnings=tuple(tr.warnings), wire_trace=w_trace)
        out_chunks.extend(ln.encode("utf-8") for ln in tail)
        usage = tr.get_usage()
        body = (
            ir_to_response(
                tr.get_canonical_response(),
                src_proto,
                usage=usage,
                model_id=rb.model_id,
                issuer_id=open_stream.issuer_id,
                session_id=session_id,
                sidecar=sidecar,
                capabilities=client_caps,
            )
            if bridge_to_json
            else None
        )
        return StreamConsumerResult(
            True,
            200,
            body=body,
            chunks=tuple(out_chunks),
            usage=usage,
            warnings=tuple(tr.warnings),
            wire_trace=w_trace,
        )
    except (httpx.TimeoutException, TimeoutError) as exc:
        return StreamConsumerResult(
            False,
            504,
            error_message=sanitize_error_message(exc, known_secrets=open_stream.known_secrets),
            warnings=tuple(tr.warnings) if tr is not None else (),
            wire_trace=tr.wire_trace_summary() if tr is not None else None,
        )
    except (httpx.HTTPError, OSError, ValueError, ProtocolBridgeError) as exc:
        return StreamConsumerResult(
            False,
            502,
            error_message=sanitize_error_message(exc, known_secrets=open_stream.known_secrets),
            warnings=tuple(tr.warnings) if tr is not None else (),
            wire_trace=tr.wire_trace_summary() if tr is not None else None,
        )
    finally:
        with anyio.CancelScope(shield=True):
            await open_stream.aclose()
