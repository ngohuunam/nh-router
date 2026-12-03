"""[ATOM] L3_protocol_bridge/stream_sse_consumer — Non-stream response translation and buffered SSE consumer
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: owner | Inputs: raw_body or OpenUpstreamStream -> Outputs: translated dict/usage or StreamConsumerResult
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from contextlib import suppress
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import anyio
import httpx
from protocol_bridge import (
    CanonicalUsage, DiagnosticWarning, ProtocolBridgeError, ProtocolCapabilities, SidecarStore,
    create_stream_translator, extract_canonical_usage, ir_to_response, translate_response,
)
from protocol_bridge.types import ProtocolName

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.log_correlation import (
    bind_log_context, get_active_secrets, get_event_collector, get_log_context,
)
from app.atoms.L1_persistence.sqlite_tx import DbPath
from app.atoms.L2_domain.error_script_engine import persist_credential_success, sanitize_error_message
from app.atoms.L3_protocol_bridge.bridge_diagnostics import (
    build_non_sse_stream_warning, has_explicit_non_sse_content_type, redact_nested_secrets, serialize_warnings,
)
from app.atoms.L3_protocol_bridge.log_event_codec import extract_sse_error_status
from app.atoms.L3_protocol_bridge.upstream_attempt_io import classify_and_record_turn_failure, note_turn_success
from app.atoms.L3_protocol_bridge.upstream_http_executor import (
    AttemptTrace, ExecutionOptions, OpenUpstreamStream, StreamConsumerResult,
)
from app.atoms.L3_protocol_bridge.upstream_http_probe import read_bounded_bytes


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
        inner = self._inner
        if inner is not None and not getattr(inner, "ag_running", False) and callable(fn := getattr(inner, "aclose", None)):
            with bind_log_context(self._ctx, collector=self._collector, active_secrets=self._secrets):
                with anyio.CancelScope(shield=True):
                    try:
                        await fn()
                    except RuntimeError as exc:
                        if "already running" not in str(exc):
                            raise


def encode_sse_lines(
    lines: Iterable[str],
    *,
    known_secrets: Iterable[str] = (),
    redact: bool = False,
) -> bytes:
    secs = tuple(known_secrets)
    out = [(redact_secrets(ln, known_secrets=secs) if redact else ln).encode("utf-8") for ln in lines]
    return b"".join(out)


def sse_frame_separator(tail_bytes: bytes) -> bytes:
    if not tail_bytes or tail_bytes.endswith(b"\n\n") or tail_bytes.endswith(b"\r\n\r\n"):
        return b""
    return b"\n" if tail_bytes.endswith(b"\n") else b"\n\n"


def translate_non_stream_response(
    raw_body: Mapping[str, Any], *, up_proto: ProtocolName, src_proto: ProtocolName, target_model: str,
    issuer_id: str, session_id: str, sidecar: SidecarStore | None, unalias_tools: Mapping[str, str] | None,
    dst_caps: ProtocolCapabilities, client_caps: ProtocolCapabilities,
) -> tuple[dict[str, Any], CanonicalUsage, list[DiagnosticWarning]]:
    warns: list[DiagnosticWarning] = []
    out = translate_response(
        raw_body, up_proto, src_proto, model_id=target_model, issuer_id=issuer_id, session_id=session_id,
        sidecar=sidecar, unalias_tools=unalias_tools, capabilities=dst_caps, dst_capabilities=client_caps, warnings=warns,
    )
    usage_body = raw_body
    # Nonstandard JSON gateway flow only; the SDK has already validated this envelope.
    # Official top-level choices and all SSE paths retain their existing accounting.
    if up_proto == "openai" and getattr(dst_caps, "chat_response_envelope", "none") == "data" and "choices" not in raw_body:
        nested = raw_body.get("data")
        if isinstance(nested, Mapping):
            usage_body = nested
    return out, extract_canonical_usage(usage_body, up_proto), warns


async def consume_upstream_stream(
    open_stream: OpenUpstreamStream, *, src_proto: ProtocolName, session_id: str,
    sidecar: SidecarStore | None, client_caps: ProtocolCapabilities, bridge_to_json: bool,
) -> StreamConsumerResult:
    rb, tx = open_stream.resolved_bridge, open_stream.effective_tx
    tr: Any = None
    out_chunks: list[bytes] = []
    try:
        if has_explicit_non_sse_content_type(open_stream.response.headers):
            raw_b = await read_bounded_bytes(open_stream.response, max_bytes=262144)
            warn, err_ws = build_non_sse_stream_warning(
                open_stream.response.status_code, open_stream.response.headers.get("content-type", ""),
                raw_b, dst_proto=rb.up_proto, known_secrets=open_stream.known_secrets,
            )
            return StreamConsumerResult(
                False, 502, error_message=warn.message, warnings=(warn,),
                error_wire_shape=err_ws, error_class="stream_error",
            )
        tr = create_stream_translator(
            rb.up_proto, src_proto, model_id=rb.model_id, issuer_id=open_stream.issuer_id,
            session_id=session_id, include_usage=True, sidecar=sidecar, unalias_tools=tx.tool_alias_map,
            capabilities=rb.capabilities, dst_capabilities=client_caps, verify_outbound=True,
        )
        async for raw in open_stream.response.aiter_bytes():
            out_chunks.extend(ln.encode("utf-8") for ln in tr.feed_sse_bytes(raw))
        tail = tr.finalize()
        w_trace = tr.wire_trace_summary()
        if not tr.is_complete or tr.terminal_error is not None:
            raw_msg = str((tr.terminal_error or {}).get("message") or "Upstream stream incomplete")
            msg = redact_secrets(raw_msg, known_secrets=open_stream.known_secrets)
            term_err = (
                redact_nested_secrets(tr.terminal_error, open_stream.known_secrets)
                if tr.terminal_error is not None else None
            )
            st_code = extract_sse_error_status(tr.terminal_error) if tr.terminal_error is not None else 502
            return StreamConsumerResult(
                False, st_code, error_message=msg, warnings=tuple(tr.warnings),
                wire_trace=w_trace, error_class="stream_error", terminal_error=term_err,
            )
        out_chunks.extend(ln.encode("utf-8") for ln in tail)
        usage = tr.get_usage()
        body = (
            ir_to_response(
                tr.get_canonical_response(), src_proto, usage=usage, model_id=rb.model_id,
                issuer_id=open_stream.issuer_id, session_id=session_id, sidecar=sidecar, capabilities=client_caps,
            )
            if bridge_to_json else None
        )
        return StreamConsumerResult(
            True, 200, body=body, chunks=tuple(out_chunks), usage=usage,
            warnings=tuple(tr.warnings), wire_trace=w_trace,
        )
    except (httpx.TimeoutException, TimeoutError) as exc:
        return StreamConsumerResult(
            False, 504, error_message=sanitize_error_message(exc, known_secrets=open_stream.known_secrets),
            warnings=tuple(tr.warnings) if tr is not None else (),
            wire_trace=tr.wire_trace_summary() if tr is not None else None, error_class="timeout",
        )
    except (httpx.HTTPError, OSError, ValueError, ProtocolBridgeError) as exc:
        return StreamConsumerResult(
            False, 502, error_message=sanitize_error_message(exc, known_secrets=open_stream.known_secrets),
            warnings=tuple(tr.warnings) if tr is not None else (),
            wire_trace=tr.wire_trace_summary() if tr is not None else None, error_class="stream_error",
        )
    finally:
        with anyio.CancelScope(shield=True):
            await open_stream.aclose()


def merge_live_attempt_traces(
    open_stream: OpenUpstreamStream,
    tr_warnings: tuple[DiagnosticWarning, ...],
    *,
    stream_ok: bool, final_st: int, err_cls: str, err_msg: str, ms: float,
    script_action: str = "", error_code: str = "", error_wire_shape: Any = None,
) -> tuple[AttemptTrace, ...]:
    atts = open_stream.attempts
    if not atts:
        return atts
    base_w = atts[-1].warnings or (
        () if open_stream.has_prior_error else tuple(serialize_warnings(open_stream.warnings))
    )
    merged_w = (*base_w, *serialize_warnings(tr_warnings)) if tr_warnings else base_w
    if not stream_ok:
        clean_em = sanitize_error_message(err_msg, known_secrets=open_stream.known_secrets)
        return (*atts[:-1], replace(
            atts[-1], status_code=final_st, error_class=err_cls,
            error_message=clean_em, latency_ms=ms, warnings=merged_w,
            script_action=script_action or atts[-1].script_action,
            error_code=error_code or atts[-1].error_code,
            error_wire_shape=error_wire_shape if error_wire_shape is not None else atts[-1].error_wire_shape,
        ))
    eff_ms = ms if ms > atts[-1].latency_ms else atts[-1].latency_ms
    if merged_w != atts[-1].warnings or eff_ms != atts[-1].latency_ms:
        return (*atts[:-1], replace(atts[-1], latency_ms=eff_ms, warnings=merged_w))
    return atts


def finalize_live_sse_turn_state(
    open_stream: OpenUpstreamStream,
    *,
    session_id: str,
    turn_id: str,
    turn_source: str,
    db_path: DbPath | None,
    stream_ok: bool,
    terminal_error: Mapping[str, Any] | None,
    err_msg: str,
    ts: float,
) -> None:
    cred, leg, prov = open_stream.cred, open_stream.leg, open_stream.provider
    cid = str(getattr(cred, "id", "") or getattr(cred, "cred_id", "") or "")
    kfp = str(getattr(cred, "key_fingerprint", "") or "")
    lid, pid = str(getattr(leg, "id", "") or ""), str(getattr(prov, "id", "") or "")
    t_opts = ExecutionOptions(db_path=db_path, session_id=session_id, turn_id=turn_id, turn_source=turn_source)
    if stream_ok:
        persist_credential_success(db_path, cid, ts)
        note_turn_success(t_opts, provider_id=pid, leg_id=lid, cred_id=cid, key_fingerprint=kfp, ts=ts)
    elif terminal_error is not None:
        with suppress(Exception):
            classify_and_record_turn_failure(
                cand=SimpleNamespace(leg=leg, provider=prov, credentials=(cred,) if cred is not None else ()),
                cid=cid, st=extract_sse_error_status(terminal_error), clean_err=err_msg, net_exc=None,
                ctype=str(getattr(cred, "cred_type", "api_key") or "api_key"),
                ts=ts, opts=t_opts, sse_terminal=True,
            )
