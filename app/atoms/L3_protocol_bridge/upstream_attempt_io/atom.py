"""[ATOM] L3_protocol_bridge/upstream_attempt_io — Per-attempt wire preparation and non-stream JSON response handler
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: InboundContext, RouteSelection candidate, httpx.Response -> Outputs: prepared wire tuple | parsed JSON outcome
"""
from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import replace
from typing import Any

import httpx
from protocol_bridge import DiagnosticWarning, InvalidProtocolPayloadError, ProtocolBridgeError, RequestTranslation, SidecarStore

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.log_correlation import (LogCorrelationContext, bind_log_context,
    get_log_context, record_context_event)
from app.atoms.L0_foundation.ssrf_net_guard import SsrfBlockedError
from app.atoms.L1_persistence.turn_usage_tracker import get_turn_usage, mark_turn_exhausted, record_turn_success
from app.atoms.L2_domain.error_script_engine import FailureClassification, classify_upstream_failure
from app.atoms.L2_domain.turn_limit_policy import (
    classify_turn_limit_gate_reason, evaluate_turn_limit_gate, is_credential_turn_usable, resolve_reactive_exhaust_target,
)
from app.atoms.L3_protocol_bridge.bridge_client_pool import ResolvedLegBridge
from app.atoms.L3_protocol_bridge.bridge_diagnostics import redact_nested_secrets, summarize_upstream_error
from app.atoms.L3_protocol_bridge.inbound_adapter import InboundContext
from app.atoms.L3_protocol_bridge.outbound_translator import (
    OutboundCredentialError, OutboundTranslation, build_media_wire, decrypt_credential_secret, translate_for_attempt,
)
from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions, StreamConsumerResult, _cid, _f
from app.atoms.L3_protocol_bridge.vision_request_diagnostics import record_vision_request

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
def sync_attempt_log_context(attempt_no: int, secrets: list[str] | None = None) -> Iterator[LogCorrelationContext | None]:
    cur = get_log_context()
    if cur is None or (cur.attempt_no == attempt_no and secrets is None):
        yield cur
        return
    with bind_log_context(attempt_no=attempt_no, active_secrets=secrets) as updated:
        yield updated


def prepare_attempt_wire(
    *, inbound: InboundContext | None, rb: ResolvedLegBridge | None, cand: Any, cred: Any,
    endpoint_path: str, media_payload: Mapping[str, Any] | None, sc: SidecarStore | None,
    opts: ExecutionOptions, secrets: list[str], warnings: list[DiagnosticWarning], eff_iid: str,
) -> tuple[OutboundTranslation | None, str, dict[str, str], dict[str, Any], bool, str, dict[str, str], str]:
    hk_um, hk_ua, hk_hdrs = _f(cand, "hook_ua_mode"), _f(cand, "hook_user_agent"), _f(cand, "hook_headers")
    if inbound is not None and rb is not None:
        record_vision_request(inbound.original_payload, stage="client_req", protocol=inbound.src_proto,
                              leg=cand.leg, profile=getattr(inbound, 'profile', None))
        tr = translate_for_attempt(
            original_payload=inbound.original_payload, src_proto=inbound.src_proto, up_proto=rb.up_proto,
            leg=cand.leg, provider=cand.provider, cred=cred, session_id=inbound.session_id, sidecar=sc,
            capabilities=rb.capabilities, route_stream_flag=inbound.route_stream_flag,
            include_stream_usage=opts.include_stream_usage, inbound_headers=opts.inbound_headers,
            passthrough_mock_headers=opts.passthrough_mock_headers, aead_key=opts.aead_key,
            hook_ua_mode=hk_um, hook_user_agent=hk_ua, hook_headers=hk_hdrs,
            reasoning_effort_override=inbound.reasoning_effort_override,
            db_path=opts.db_path, snapshot_store=opts.snapshot_store,
        )
        record_vision_request(tr.tx.payload, stage="upstream_req", protocol=tr.dst_proto,
                              leg=cand.leg, profile=getattr(inbound, 'profile', None))
        new_iid = tr.issuer_id or eff_iid
        warnings.extend(tr.warnings)
        with suppress(OutboundCredentialError):
            if (sec := decrypt_credential_secret(cred, aead_key=opts.aead_key)) not in secrets:
                secrets.append(sec)
        for name, value in tr.headers.items():
            if name.lower() in ("authorization", "x-api-key", "x-goog-api-key"):
                secret = value[7:] if value.lower().startswith("bearer ") else value
                if secret and secret not in secrets:
                    secrets.append(secret)
        return tr, tr.url, tr.headers, tr.tx.payload, tr.upstream_stream, tr.dst_proto, tr.base_headers, new_iid
    url, hdrs, pay, sec = build_media_wire(
        endpoint_path, media_payload or {}, cand.provider, cand.leg, cred,
        aead_key=opts.aead_key, inbound_headers=opts.inbound_headers,
        passthrough_mock_headers=opts.passthrough_mock_headers,
        hook_ua_mode=hk_um, hook_user_agent=hk_ua, hook_headers=hk_hdrs,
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
) -> tuple[bool, dict[str, Any] | None, StreamConsumerResult | None, int, str, BaseException | None, dict[str, Any] | None]:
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
        except (InvalidProtocolPayloadError, ProtocolBridgeError, ValueError) as exc:
            det = getattr(exc, "details", None)
            ws = redact_nested_secrets(det.get("wire_shape") if isinstance(det, Mapping) else None, secs)
            code = str(getattr(exc, "code", "") or "invalid_upstream_payload")
            LOGGER.warning("Upstream response invalid code=%s", code, extra={"pb_code": code, "pb_wire_shape": ws})
            msg = redact_secrets(str(exc), known_secrets=secs)
            record_context_event({
                "severity": "WARNING", "category": "response_drift", "event_code": "NH_UPSTREAM_INVALID_PAYLOAD",
                "source": "upstream_attempt_io", "field": code,
                "spec_ref": str(getattr(exc, "spec_ref", "") or ""), "message_redacted": msg, "wire_shape": ws,
            })
            base_err = exc.to_error_dict() if hasattr(exc, "to_error_dict") else {"error": {"message": msg, "code": code}}
            err_body = redact_nested_secrets({**base_err, "wire_shape": ws}, secs)
            return False, None, None, 502, msg, exc, err_body
    return True, raw_d, bs_res, resp.status_code, "", None, None


def resolve_turn_opts(opts: ExecutionOptions, inbound: InboundContext | None) -> ExecutionOptions:
    if inbound is None or (opts.session_id and opts.turn_id):
        return opts
    return replace(
        opts, session_id=opts.session_id or inbound.session_id,
        turn_id=opts.turn_id or inbound.turn_id, turn_source=opts.turn_source or inbound.turn_source,
    )


def filter_cand_turn_creds(cand: Any, opts: ExecutionOptions, ts: float) -> tuple[Any, ...]:
    creds = tuple(getattr(cand, "credentials", ()) or ())
    if not creds or not opts.session_id:
        return creds
    lid = str(_f(cand.leg, "id", "") or "")
    tu = get_turn_usage(opts.db_path, opts.session_id, opts.turn_id, turn_source=opts.turn_source, now=ts)
    return tuple(c for c in creds if is_credential_turn_usable(c, lid, tu))


def check_cand_turn_gate(cand: Any, opts: ExecutionOptions, ts: float) -> tuple[bool, str]:
    if not opts.session_id:
        return True, ""
    tu = get_turn_usage(opts.db_path, opts.session_id, opts.turn_id, turn_source=opts.turn_source, now=ts)
    ok, reason = evaluate_turn_limit_gate(cand.leg, cand.provider, tu)
    lid = str(_f(cand.leg, "id", "") or "")
    if ok and cand.credentials and not any(is_credential_turn_usable(c, lid, tu) for c in cand.credentials):
        ok, reason = False, "Key hết lượt prompt (upstream chặn)"
    if not ok:
        pid = str(_f(cand.provider, "id", "") or "")
        scope = classify_turn_limit_gate_reason(reason) or "leg"
        LOGGER.warning(
            "Turn limit failover gate blocked leg=%s provider=%s scope=%s: %s",
            lid, pid, scope, reason, extra={"code": "NH_TURN_LIMIT_BLOCKED", "field": scope},
        )
        record_context_event({
            "severity": "WARNING", "category": "routing_gate", "event_code": "NH_TURN_LIMIT_BLOCKED",
            "source": "upstream_attempt_io", "leg_id": lid, "provider_id": pid, "field": scope,
            "message_redacted": reason, "context": {"scope": scope, "phase": "failover"},
        })
    return ok, reason


def note_turn_success(
    opts: ExecutionOptions, *, provider_id: str, leg_id: str, cred_id: str, key_fingerprint: str, ts: float,
) -> None:
    record_turn_success(
        opts.db_path, opts.session_id, opts.turn_id, provider_id=provider_id, leg_id=leg_id,
        cred_id=cred_id, key_fingerprint=key_fingerprint, turn_source=opts.turn_source, now=ts,
    )


def classify_and_record_turn_failure(
    *, cand: Any, cid: str, st: int, clean_err: str, net_exc: BaseException | None,
    ctype: str, ts: float, opts: ExecutionOptions, sse_terminal: bool = False,
    terminal_error: Mapping[str, Any] | None = None,
) -> FailureClassification:
    if isinstance(net_exc, SsrfBlockedError):
        if net_exc.code == "dns_resolution_failed":
            return FailureClassification("5xx", "dns_resolution_failed", 502, force_next_leg=False, reason=clean_err)
        return FailureClassification("ssrf_blocked", "ssrf_blocked", 502, force_next_leg=True, reason=clean_err)
    active_c = next((c for c in cand.credentials if _cid(c) == cid), cand.credentials[0] if cand.credentials else None)
    tl_pats = _f(cand.provider, "turn_limit_error_patterns", ()) or ()
    tl_scope, tl_eid, tl_limit_scope = resolve_reactive_exhaust_target(cand.provider, cand.leg, active_c)
    cls = classify_upstream_failure(
        status_code=st or None, body_text=clean_err, exc=net_exc, stream_started=False,
        billing_mode=str(_f(cand.provider, "billing_mode", "topup")),
        reset_day=_f(cand.provider, "reset_day", 1), is_oauth=(ctype == "oauth"),
        turn_limit_patterns=tl_pats, turn_limit_force_next_leg=(tl_scope != "credential"),
        sse_terminal=sse_terminal or bool(getattr(net_exc, "sse_terminal", False)), terminal_error=terminal_error, now=ts,
    )
    if cls.failure_kind == "turn_limit_reached":
        lid, pid = str(_f(cand.leg, "id", "")), str(_f(cand.provider, "id", ""))
        mark_turn_exhausted(
            opts.db_path, opts.session_id, opts.turn_id, scope=tl_scope,
            entity_id=tl_eid, turn_source=opts.turn_source, limit_scope=tl_limit_scope, now=ts,
        )
        LOGGER.warning(
            "Upstream turn limit hit leg=%s provider=%s scope=%s entity=%s status=%s", lid, pid, tl_scope, tl_eid, st,
            extra={"code": "NH_TURN_LIMIT_REACTIVE", "field": tl_scope},
        )
        record_context_event({"severity": "WARNING", "category": "routing_gate", "event_code": "NH_TURN_LIMIT_REACTIVE",
            "source": "upstream_attempt_io", "leg_id": lid, "provider_id": pid, "field": tl_scope,
            "message_redacted": f"Upstream turn limit hit ({tl_scope}={tl_eid})",
            "context": {"scope": tl_scope, "entity_id": tl_eid, "limit_scope": tl_limit_scope, "status_code": st}})
    return cls
