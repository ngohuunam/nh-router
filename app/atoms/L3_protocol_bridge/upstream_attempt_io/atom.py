"""[ATOM] L3_protocol_bridge/upstream_attempt_io — Per-attempt wire preparation and non-stream JSON response handler
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: InboundContext, RouteSelection candidate, httpx.Response -> Outputs: prepared wire tuple | parsed JSON outcome
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from contextlib import suppress
from typing import Any

import httpx
from protocol_bridge import DiagnosticWarning, InvalidProtocolPayloadError, RequestTranslation, SidecarStore

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L3_protocol_bridge.bridge_client_pool import ResolvedLegBridge
from app.atoms.L3_protocol_bridge.inbound_adapter import InboundContext
from app.atoms.L3_protocol_bridge.outbound_translator import (
    OutboundCredentialError,
    OutboundTranslation,
    build_media_wire,
    decrypt_credential_secret,
    translate_for_attempt,
)
from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions, StreamConsumerResult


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


def _redact_err_val(val: Any, known_secrets: tuple[str, ...]) -> Any:
    if isinstance(val, str):
        return redact_secrets(val, known_secrets=known_secrets)
    if isinstance(val, Mapping):
        return {k: _redact_err_val(v, known_secrets) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [_redact_err_val(v, known_secrets) for v in val]
    return val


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
    try:
        raw_j = resp.json()
    except ValueError as exc:
        return False, None, None, 502, redact_secrets(f"Invalid JSON from upstream: {exc}", known_secrets=secs), exc, None
    if not isinstance(raw_j, Mapping):
        return False, None, None, 502, "Upstream JSON response must be an object", None, None
    raw_d = dict(raw_j)
    bs_res: StreamConsumerResult | None = None
    if non_stream_translator is not None and rb is not None and eff_tx is not None:
        try:
            bs_res = non_stream_translator(raw_d, rb, eff_tx)
        except InvalidProtocolPayloadError as exc:
            err_body = _redact_err_val({**exc.to_error_dict(), "wire_shape": exc.details.get("wire_shape")}, secs)
            return False, None, None, 502, redact_secrets(str(exc), known_secrets=secs), exc, err_body
    return True, raw_d, bs_res, resp.status_code, "", None, None
