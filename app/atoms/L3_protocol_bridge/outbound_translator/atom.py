"""[ATOM] L3_protocol_bridge/outbound_translator — Per-attempt request translation and media wire builder
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: Mapping, SnapshotProvider/Leg/Credential, SidecarStore -> Outputs: OutboundTranslation
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from protocol_bridge import (
    CapabilityViolationError,
    DiagnosticWarning,
    InvalidProtocolPayloadError,
    ProtocolCapabilities,
    RequestTranslation,
    SidecarStore,
    StatelessGuardError,
    UnsupportedFeatureError,
    translate_request,
)

from app.atoms.L0_foundation.crypto_aead import CryptoError, decrypt_secret, redact_secrets
from app.atoms.L0_foundation.log_correlation import record_context_event
from app.atoms.L0_foundation.prompt_text_replace import apply_prompt_replacements
from app.atoms.L3_protocol_bridge.codex_token_refresh import (
    adapt_codex_responses_wire, ensure_fresh_codex_token, is_codex_upstream, load_and_refresh_codex_cred,
)
from app.atoms.L3_protocol_bridge.outbound_probe_and_pin import (
    PinnedOutboundTarget, build_pinned_request_args, build_probe_request, extract_balance_vnd,
    extract_probe_models, prepare_pinned_target, resolve_balance_probe_target,
)
from app.atoms.L3_protocol_bridge.outbound_ua_policy import build_attempt_base_headers
from app.atoms.L3_protocol_bridge.outbound_wire_headers import (
    _AUTH_HEADER_KEYS,
    OutboundClientError,
    OutboundCredentialError,
    OutboundLegPolicyError,
    resolve_issuer_id,
    _val,
    build_auth_headers,
    build_issuer_id,
    build_upstream_url,
    decrypt_credential_secret,
    extract_provider_headers,
    merge_upstream_headers,
)

@dataclass(frozen=True, slots=True)
class OutboundTranslation:
    tx: RequestTranslation
    issuer_id: str
    dst_proto: str
    target_model: str
    leg_id: str
    cred_id: str
    url: str
    headers: dict[str, str] = field(repr=False)
    base_headers: dict[str, str] = field(repr=False)
    upstream_stream: bool
    warnings: tuple[DiagnosticWarning, ...]


def _payload_with_effort(payload: Mapping[str, Any], src_proto: str, effort: str) -> Mapping[str, Any]:
    if not effort or src_proto != "gemini_v1beta":
        return payload
    gen = payload.get("generationConfig")
    tc = gen.get("thinkingConfig") if isinstance(gen, Mapping) else None
    if isinstance(tc, Mapping) and tc.get("thinkingLevel"):
        return payload
    new_tc = {**(dict(tc) if isinstance(tc, Mapping) else {}), "thinkingLevel": effort}
    new_gen = {**(dict(gen) if isinstance(gen, Mapping) else {}), "thinkingConfig": new_tc}
    return {**dict(payload), "generationConfig": new_gen}


def _apply_provider_prompt_rules(tx: RequestTranslation, rules: Any) -> RequestTranslation:
    # Rules are normalized on save; zero-content telemetry records only rule ids and hit counts.
    payload, hits = apply_prompt_replacements(tx.payload, tx.dst_proto, rules)
    if not hits:
        return tx
    record_context_event({
        "severity": "INFO", "category": "prompt_rewrite", "event_code": "NH_PROMPT_REPLACED",
        "source": "outbound_translator", "context": {"dst_proto": tx.dst_proto, "rule_hits": hits},
    })
    return replace(tx, payload=payload)


def translate_for_attempt(
    *, original_payload: Mapping[str, Any], src_proto: str, up_proto: str, leg: Any, provider: Any, cred: Any,
    session_id: str, sidecar: SidecarStore | None, capabilities: ProtocolCapabilities | None = None,
    route_stream_flag: bool | None = None, include_stream_usage: bool = True,
    inbound_headers: Mapping[str, str] | None = None, extra_base_headers: Mapping[str, str] | None = None,
    passthrough_mock_headers: bool | None = None, aead_key: str | bytes | None = None,
    hook_ua_mode: str | None = None, hook_user_agent: str | None = None, hook_headers: Mapping[str, Any] | None = None,
    reasoning_effort_override: str = "", db_path: Any = None, snapshot_store: Any = None,
    http_client: Any = None,
) -> OutboundTranslation:
    leg_id = str(_val(leg, "id", "") or "")
    target_model = str(_val(leg, "model_id", "") or "")
    cred_id = str(_val(cred, "cred_id") or _val(cred, "id") or "")
    cred_type = str(_val(cred, "cred_type", "api_key") or "api_key")
    base_url = str(_val(provider, "base_url", "") or "")
    auth_mode = str(_val(provider, "auth_mode", "api_key") or "api_key")
    prov_extra = _val(provider, "extra", {})
    issuer_id = resolve_issuer_id(provider, leg_id, cred_id, inbound_headers, passthrough_mock_headers)
    try:
        tx = translate_request(
            _payload_with_effort(original_payload, src_proto, reasoning_effort_override),
            src_proto,  # type: ignore[arg-type]
            up_proto,  # type: ignore[arg-type]
            target_model=target_model,
            issuer_id=issuer_id,
            session_id=session_id,
            sidecar=sidecar,
            capabilities=capabilities,
            stream=route_stream_flag,
            include_stream_usage=include_stream_usage,
        )
    except (StatelessGuardError, InvalidProtocolPayloadError) as err:
        record_context_event(
            {
                "severity": "WARNING", "category": "bridge_validation",
                "event_code": "NH_BRIDGE_CLIENT_400", "source": "outbound_translator",
                "field": str(getattr(err, "code", "") or ""), "spec_ref": str(getattr(err, "spec_ref", "") or ""),
                "message_redacted": redact_secrets(str(err)),
            }
        )
        raise OutboundClientError(err) from err
    except (CapabilityViolationError, UnsupportedFeatureError) as err:
        record_context_event(
            {
                "severity": "INFO", "category": "capability",
                "event_code": "NH_BRIDGE_LEG_CAPABILITY_SKIP", "source": "outbound_translator",
                "field": str(getattr(err, "code", "") or ""), "spec_ref": str(getattr(err, "spec_ref", "") or ""),
                "message_redacted": redact_secrets(str(err)),
            }
        )
        raise OutboundLegPolicyError(err) from err
    if isinstance(prov_extra, Mapping) and (rules := prov_extra.get("prompt_replacements")):
        tx = _apply_provider_prompt_rules(tx, rules)
    auth_opt = isinstance(prov_extra, Mapping) and bool(prov_extra.get("auth_optional"))
    sec_ct = _val(cred, "secret_ciphertext", "")
    oauth_meta = _val(cred, "oauth_meta", {})
    codex = is_codex_upstream(base_url, cred_type, oauth_meta if isinstance(oauth_meta, Mapping) else None)
    if auth_opt and (not isinstance(sec_ct, str) or not sec_ct.strip()):
        secret, auth_hdrs = "", {}
    else:
        secret = decrypt_credential_secret(cred, aead_key=aead_key)
        if codex:
            if db_path is not None:
                secret, acct = load_and_refresh_codex_cred(
                    db_path, cred_id, http_client=http_client, snapshot_store=snapshot_store,
                )
                oauth_meta = {**dict(oauth_meta), "account_id": acct}
            elif (exp := float(_val(cred, "oauth_expires_at", 0.0) or 0.0)) > 0.0:
                refresh_ciphertext = _val(cred, "oauth_refresh_ciphertext", "")
                if isinstance(refresh_ciphertext, str) and refresh_ciphertext.strip():
                    try:
                        refresh_token = decrypt_secret(refresh_ciphertext, key=aead_key)
                    except CryptoError:
                        refresh_token = ""
                    refreshed_meta: dict[str, Any] = {}
                    secret = ensure_fresh_codex_token(
                        cred_id, secret, refresh_token, exp, http_client=http_client,
                        on_refreshed=refreshed_meta.update,
                    )
                    if refreshed_meta.get("account_id"):
                        oauth_meta = {**dict(oauth_meta), "account_id": refreshed_meta["account_id"]}
        auth_hdrs = build_auth_headers(tx.dst_proto, secret, auth_mode=auth_mode, cred_type=cred_type)
    base_headers = build_attempt_base_headers(
        provider=provider, auth_headers=auth_hdrs, extra_base_headers=extra_base_headers,
        inbound_headers=inbound_headers, hook_ua_mode=hook_ua_mode,
        hook_user_agent=hook_user_agent, hook_headers=hook_headers,
    )
    if codex and tx.dst_proto == "openai_responses":
        acct = str(oauth_meta.get("account_id") or "") if isinstance(oauth_meta, Mapping) else ""
        codex_pay, codex_hdrs = adapt_codex_responses_wire(tx.payload, session_id=session_id, account_id=acct, access_token=secret)
        tx = replace(tx, payload=codex_pay)
        if any(name.lower() == "user-agent" for name in base_headers):
            codex_hdrs.pop("User-Agent", None)
        base_headers = merge_upstream_headers(base_headers, codex_hdrs, passthrough_mock_headers=False)
    headers = merge_upstream_headers(
        base_headers, tx.extra_headers, inbound_headers=inbound_headers,
        passthrough_mock_headers=passthrough_mock_headers, include_anthropic_inbound=(tx.dst_proto == "anthropic"),
    )
    url = build_upstream_url(base_url, tx.dst_proto, target_model, tx.action_suffix)
    upstream_stream = bool(
        (route_stream_flag is True) or (tx.payload.get("stream") is True)
        or tx.upstream_stream_required or tx.action_suffix.startswith(":streamGenerateContent")
    )
    return OutboundTranslation(
        tx=tx, issuer_id=issuer_id, dst_proto=tx.dst_proto, target_model=target_model,
        leg_id=leg_id, cred_id=cred_id, url=url, headers=headers, base_headers=base_headers,
        upstream_stream=upstream_stream, warnings=tuple(tx.warnings),
    )


def rebuild_translation_wire(
    tx: RequestTranslation, *, base_url: str, target_model: str, base_headers: Mapping[str, str],
    inbound_headers: Mapping[str, str] | None = None, passthrough_mock_headers: bool | None = None,
    provider: Any = None, hook_ua_mode: str | None = None, hook_user_agent: str | None = None,
    hook_headers: Mapping[str, Any] | None = None,
) -> tuple[str, dict[str, str]]:
    url = build_upstream_url(base_url, tx.dst_proto, target_model, tx.action_suffix)
    headers = merge_upstream_headers(
        base_headers, tx.extra_headers, inbound_headers=inbound_headers,
        passthrough_mock_headers=passthrough_mock_headers, include_anthropic_inbound=(tx.dst_proto == "anthropic"),
        provider=provider, hook_ua_mode=hook_ua_mode, hook_user_agent=hook_user_agent, hook_headers=hook_headers,
    )
    return url, headers


def build_media_wire(
    endpoint_path: str, payload: Mapping[str, Any], provider: Any, leg: Any, cred: Any, *,
    aead_key: str | bytes | None = None, inbound_headers: Mapping[str, str] | None = None,
    passthrough_mock_headers: bool | None = None, hook_ua_mode: str | None = None,
    hook_user_agent: str | None = None, hook_headers: Mapping[str, Any] | None = None,
) -> tuple[str, dict[str, str], dict[str, Any], str]:
    sec = decrypt_credential_secret(cred, aead_key=aead_key)
    ah = build_auth_headers(
        "openai", sec, auth_mode=str(_val(provider, "auth_mode", "api_key")),
        cred_type=str(_val(cred, "cred_type", "api_key")),
    )
    bh = build_attempt_base_headers(
        provider=provider, auth_headers=ah, inbound_headers=inbound_headers,
        hook_ua_mode=hook_ua_mode, hook_user_agent=hook_user_agent, hook_headers=hook_headers,
    )
    hdrs = merge_upstream_headers(
        bh, {}, inbound_headers=inbound_headers,
        passthrough_mock_headers=passthrough_mock_headers, include_anthropic_inbound=False,
    )
    parts = urlsplit(str(_val(provider, "base_url", "")).strip())
    tail = "images/generations" if "images" in endpoint_path else "videos/generations"
    bp = parts.path.rstrip("/")
    if bp.endswith(f"/{tail}"):
        np = bp
    elif bp.endswith("/v1"):
        np = f"{bp}/{tail}"
    else:
        np = f"{bp}/v1/{tail}"
    out_pay = dict(payload)
    if (target_model := str(_val(leg, "model_id", "") or "").strip()):
        out_pay["model"] = target_model
    return urlunsplit((parts.scheme, parts.netloc, np, parts.query, parts.fragment)), hdrs, out_pay, sec
