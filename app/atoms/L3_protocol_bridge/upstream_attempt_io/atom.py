"""[ATOM] L3_protocol_bridge/upstream_attempt_io — Per-attempt wire preparation and non-stream JSON response handler
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: InboundContext, RouteSelection candidate, httpx.Response -> Outputs: prepared wire tuple | parsed JSON outcome
"""
from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager, suppress
from typing import Any

import httpx
from protocol_bridge import DiagnosticWarning, InvalidProtocolPayloadError, RequestTranslation, SidecarStore

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, bind_log_context, get_log_context, record_context_event
from app.atoms.L3_protocol_bridge.bridge_client_pool import ResolvedLegBridge
from app.atoms.L3_protocol_bridge.bridge_diagnostics import redact_nested_secrets, summarize_upstream_error
from app.atoms.L3_protocol_bridge.inbound_adapter import InboundContext
from app.atoms.L3_protocol_bridge.outbound_translator import (
    OutboundCredentialError,
    OutboundTranslation,
    build_media_wire,
    decrypt_credential_secret,
    translate_for_attempt,
)
from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions, StreamConsumerResult

LOGGER = logging.getLogger(__name__)


@contextmanager
def bind_attempt_log_context(
    attempt_no: int,
    leg_id: str,
    provider_id: str,
    cred: Any,
    aead_key: bytes | str | None,
    secrets: list[str],
) -> Iterator[LogCorrelationContext]:
    with suppress(OutboundCredentialError):
        if (sec := decrypt_credential_secret(cred, aead_key=aead_key)) and sec not in secrets:
            secrets.append(sec)
    with bind_log_context(
        attempt_no=attempt_no,
        leg_id=leg_id,
        provider_id=provider_id,
        stage="upstream",
        active_secrets=secrets,
    ) as ctx:
        yield ctx


@contextmanager
def sync_attempt_log_context(attempt_no: int) -> Iterator[LogCorrelationContext | None]:
    cur = get_log_context()
    if cur is None or cur.attempt_no == attempt_no:
        yield cur
        return
    with bind_log_context(attempt_no=attempt_no) as updated:
        yield updated


def prepare_attempt_wire(
    *,
    inbound: InboundContext | None,
    rb: ResolvedLegBridge | None,
    cand: Any,
    cred: Any,
    endpoint_path: str,
    media_payload: Mapping[str, Any] | None,
    sc: SidecarStore | None,
    opts: ExecutionOptions,
    secrets: list[str],
    warnings: list[DiagnosticWarning],
    eff_iid: str,
) -> tuple[OutboundTranslation | None, str, dict[str, str], dict[str, Any], bool, str, dict[str, str], str]:
    if inbound is not None and rb is not None:
        tr = translate_for_attempt(
            original_payload=inbound.original_payload,
            src_proto=inbound.src_proto,
            up_proto=rb.up_proto,
            leg=cand.leg,
            provider=cand.provider,
            cred=cred,
            session_id=inbound.session_id,
            sidecar=sc,
            capabilities=rb.capabilities,
            route_stream_flag=inbound.route_stream_flag,
            include_stream_usage=opts.include_stream_usage,
            inbound_headers=opts.inbound_headers,
            passthrough_mock_headers=opts.passthrough_mock_headers,
            aead_key=opts.aead_key,
        )
        new_iid = tr.issuer_id or eff_iid
        warnings.extend(tr.warnings)
        with suppress(OutboundCredentialError):
            if (sec := decrypt_credential_secret(cred, aead_key=opts.aead_key)) not in secrets:
                secrets.append(sec)
        return tr, tr.url, tr.headers, tr.tx.payload, tr.upstream_stream, tr.dst_proto, tr.base_headers, new_iid
    url, hdrs, pay, sec = build_media_wire(
        endpoint_path,
        media_payload or {},
        cand.provider,
        cand.leg,
        cred,
        aead_key=opts.aead_key,
        inbound_headers=opts.inbound_headers,
        passthrough_mock_headers=opts.passthrough_mock_headers,
    )
    if sec not in secrets:
        secrets.append(sec)
    return None, url, hdrs, pay, False, "openai", {}, eff_iid


def handle_non_stream_response(
    resp: httpx.Response,
    rb: ResolvedLegBridge | None,
    eff_tx: RequestTranslation | None,
    non_stream_translator: Callable[[dict[str, Any], ResolvedLegBridge, RequestTranslation], StreamConsumerResult] | None,
    *,
    known_secrets: Iterable[str] = (),
) -> tuple[
    bool,
    dict[str, Any] | None,
    StreamConsumerResult | None,
    int,
    str,
    BaseException | None,
    dict[str, Any] | None,
]:
    secs = tuple(known_secrets)
    dst_p = str(getattr(rb, "up_proto", "") or "")
    try:
        raw_j = resp.json()
    except ValueError as exc:
        err_ws = summarize_upstream_error(resp.status_code, resp.text, dst_proto=dst_p, known_secrets=secs)
        msg = redact_secrets(f"Invalid JSON from upstream: {exc}", known_secrets=secs)
        LOGGER.warning("Upstream non-stream invalid JSON status=%s", resp.status_code, extra={"pb_wire_shape": err_ws})
        record_context_event({
            "severity": "WARNING", "category": "response_drift", "event_code": "NH_UPSTREAM_INVALID_PAYLOAD",
            "source": "upstream_attempt_io", "message_redacted": msg, "wire_shape": err_ws,
        })
        err_body = {"error": {"message": msg, "code": "invalid_upstream_json"}, "wire_shape": err_ws}
        return False, None, None, 502, msg, exc, err_body
    if not isinstance(raw_j, Mapping):
        err_ws = summarize_upstream_error(resp.status_code, raw_j, dst_proto=dst_p, known_secrets=secs)
        msg = "Upstream JSON response must be an object"
        LOGGER.warning("Upstream non-stream JSON non-object status=%s", resp.status_code, extra={"pb_wire_shape": err_ws})
        record_context_event({
            "severity": "WARNING", "category": "response_drift", "event_code": "NH_UPSTREAM_INVALID_PAYLOAD",
            "source": "upstream_attempt_io", "message_redacted": msg, "wire_shape": err_ws,
        })
        err_body = {"error": {"message": msg, "code": "invalid_upstream_json"}, "wire_shape": err_ws}
        return False, None, None, 502, msg, None, err_body
    raw_d = dict(raw_j)
    bs_res: StreamConsumerResult | None = None
    if non_stream_translator is not None and rb is not None and eff_tx is not None:
        try:
            bs_res = non_stream_translator(raw_d, rb, eff_tx)
        except InvalidProtocolPayloadError as exc:
            ws = redact_nested_secrets(exc.details.get("wire_shape"), secs)
            LOGGER.warning(
                "Upstream response missing container code=%s",
                exc.code,
                extra={"pb_code": exc.code, "pb_wire_shape": ws},
            )
            msg = redact_secrets(str(exc), known_secrets=secs)
            record_context_event({
                "severity": "WARNING", "category": "response_drift", "event_code": "NH_UPSTREAM_INVALID_PAYLOAD",
                "source": "upstream_attempt_io", "field": str(getattr(exc, "code", "") or ""),
                "spec_ref": str(getattr(exc, "spec_ref", "") or ""), "message_redacted": msg, "wire_shape": ws,
            })
            err_body = redact_nested_secrets({**exc.to_error_dict(), "wire_shape": ws}, secs)
            return False, None, None, 502, msg, exc, err_body
    return True, raw_d, bs_res, resp.status_code, "", None, None
