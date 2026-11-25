"""[ATOM] L3_protocol_bridge/outbound_wire_headers — Outbound errors, AEAD secret decrypt, URL & header merge
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: provider/cred/headers/base_url -> Outputs: URL str, merged headers dict, issuer_id
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from protocol_bridge import InvalidProtocolPayloadError, ProtocolBridgeError

from app.atoms.L0_foundation.crypto_aead import CryptoError, decrypt_secret
from app.config import get_settings

_GEMINI_MODEL_ACTION_RE = re.compile(r"^(.*?/models/[^/:]+)(?::[^/]*)?$")
_STATIC_URL_PATHS = {"openai": "/chat/completions", "anthropic": "/messages", "openai_responses": "/responses"}
_AUTH_HEADER_KEYS = frozenset({"authorization", "x-api-key", "x-goog-api-key"})
_STRIP_PROV_HDRS = _AUTH_HEADER_KEYS | frozenset(
    {
        "host", "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
        "te", "trailers", "transfer-encoding", "upgrade", "content-length",
        "x-auth-token", "anthropic-api-key", "openai-api-key",
    }
)


_HDR_TOKEN_RE = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")


def _is_clean_ascii(val: str) -> bool:
    return not any(ord(c) < 32 or ord(c) >= 127 for c in val)


def _chk_inbound_hdr(name: str, val: str) -> None:
    if not _is_clean_ascii(val):
        raise OutboundClientError(
            InvalidProtocolPayloadError(f"Invalid character in {name} header", code="invalid_header", http_status=400)
        )


class _TranslatedBridgeError(Exception):
    def __init__(self, bridge_err: ProtocolBridgeError) -> None:
        super().__init__(str(bridge_err))
        self.bridge_err = bridge_err
        self.http_status = int(getattr(bridge_err, "http_status", 400))
        self.code = str(getattr(bridge_err, "code", "protocol_bridge_error"))
        self.spec_ref = str(getattr(bridge_err, "spec_ref", ""))
        self.details = dict(getattr(bridge_err, "details", {}) or {})

    def to_error_dict(self) -> dict[str, Any]:
        return self.bridge_err.to_error_dict()


class OutboundClientError(_TranslatedBridgeError):
    """Client 4xx error (StatelessGuardError, InvalidProtocolPayloadError); never failover."""


class OutboundLegPolicyError(_TranslatedBridgeError):
    """Leg capability/feature mismatch; break credential loop and failover to next leg."""


class OutboundCredentialError(ValueError):
    """Missing or undecryptable upstream credential secret."""


def _val(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    return obj.get(name, default) if isinstance(obj, Mapping) else getattr(obj, name, default)


def build_issuer_id(leg_id: str, cred_id: str) -> str:
    lid, cid = str(leg_id or "").strip(), str(cred_id or "").strip()
    if not lid or not cid:
        raise ValueError("leg_id and cred_id must be non-empty for issuer_id.")
    return f"{lid}:{cid}"


def decrypt_credential_secret(cred: Any, *, aead_key: str | bytes | None = None) -> str:
    ct = _val(cred, "secret_ciphertext", "")
    if not isinstance(ct, str) or not ct.strip():
        raise OutboundCredentialError("Missing credential secret_ciphertext.")
    try:
        plain = decrypt_secret(ct, key=aead_key)
    except CryptoError as exc:
        raise OutboundCredentialError("Failed to decrypt upstream credential secret.") from exc
    if not plain:
        raise OutboundCredentialError("Decrypted upstream credential secret is empty.")
    return plain


def build_auth_headers(
    dst_proto: str,
    secret: str,
    *,
    auth_mode: str = "api_key",
    cred_type: str = "api_key",
) -> dict[str, str]:
    sec = str(secret or "").strip()
    if not sec or not _is_clean_ascii(sec):
        raise OutboundCredentialError("Upstream credential secret cannot be empty or non-ASCII.")
    is_oauth = (cred_type == "oauth") or (auth_mode == "oauth" and cred_type != "api_key")
    if dst_proto in ("openai", "openai_responses"):
        return {"Authorization": f"Bearer {sec}"}
    if dst_proto == "anthropic":
        return {"Authorization": f"Bearer {sec}"} if is_oauth else {"x-api-key": sec}
    if dst_proto == "gemini_v1beta":
        return {"Authorization": f"Bearer {sec}"} if is_oauth else {"x-goog-api-key": sec}
    raise ValueError(f"Unsupported dst_proto: {dst_proto!r}")


def build_upstream_url(base_url: str, dst_proto: str, target_model: str, action_suffix: str = "") -> str:
    raw = str(base_url or "").strip()
    if not raw:
        raise ValueError("base_url must be non-empty.")
    parts = urlsplit(raw)
    path = parts.path.rstrip("/")
    if (tail := _STATIC_URL_PATHS.get(dst_proto)) is not None:
        if path.endswith(f"/v1{tail}") or path.endswith(tail):
            new_path = path
        elif path.endswith("/v1"):
            new_path = f"{path}{tail}"
        else:
            new_path = f"{path}/v1{tail}"
        return urlunsplit((parts.scheme, parts.netloc, new_path, parts.query, parts.fragment))
    if dst_proto == "gemini_v1beta":
        raw_suffix = (action_suffix or ":generateContent").strip()
        if not raw_suffix.startswith(":"):
            raw_suffix = f":{raw_suffix}"
        suffix_action, _, suffix_query = raw_suffix.partition("?")
        model = str(target_model or "").strip().removeprefix("models/")
        if (m := _GEMINI_MODEL_ACTION_RE.match(path)) is not None:
            new_path = f"{m.group(1)}{suffix_action}"
        else:
            if not model:
                raise ValueError("target_model is required for gemini_v1beta URL.")
            if path.endswith("/models"):
                new_path = f"{path}/{model}{suffix_action}"
            elif path.endswith("/v1beta"):
                new_path = f"{path}/models/{model}{suffix_action}"
            else:
                new_path = f"{path}/v1beta/models/{model}{suffix_action}"
        q_items = parse_qsl(parts.query, keep_blank_values=True)
        if suffix_query:
            s_items = parse_qsl(suffix_query, keep_blank_values=True)
            s_keys = {k for k, _ in s_items}
            q_items = [(k, v) for k, v in q_items if k not in s_keys] + s_items
        return urlunsplit((parts.scheme, parts.netloc, new_path, urlencode(q_items, doseq=True), parts.fragment))
    raise ValueError(f"Unsupported dst_proto: {dst_proto!r}")


def _set_header_ci(merged: dict[str, str], key_by_lower: dict[str, str], raw_k: str, raw_v: str) -> None:
    lk = raw_k.lower()
    if lk == "anthropic-beta":
        old_key = key_by_lower.get(lk)
        existing = merged.pop(old_key, "") if old_key is not None else ""
        deduped = list(
            dict.fromkeys(t.strip() for part in (existing, raw_v) for t in str(part).split(",") if t.strip())
        )
        if deduped:
            key_by_lower[lk], merged[raw_k] = raw_k, ",".join(deduped)
        else:
            key_by_lower.pop(lk, None)
        return
    if (old_key := key_by_lower.get(lk)) is not None and old_key != raw_k:
        merged.pop(old_key, None)
    key_by_lower[lk], merged[raw_k] = raw_k, str(raw_v)


def extract_provider_headers(provider: Any) -> dict[str, str]:
    prov_extra = _val(provider, "extra", {})
    prov_hdrs: dict[str, str] = {}
    prov_keys: dict[str, str] = {}
    if isinstance(prov_extra, Mapping):
        for hk in ("extra_headers", "headers"):
            if isinstance((sub := prov_extra.get(hk)), Mapping):
                for rk, rv in sub.items():
                    sk, sv = str(rk).strip(), "" if rv is None else str(rv)
                    ok_name = sk and sk.lower() not in _STRIP_PROV_HDRS and _is_clean_ascii(sk) and _HDR_TOKEN_RE.fullmatch(sk)
                    if rv is not None and ok_name and _is_clean_ascii(sv):
                        _set_header_ci(prov_hdrs, prov_keys, sk, sv)
    return prov_hdrs


def _resolve_mock_headers(inbound_headers: Mapping[str, str] | None, allow_mock: bool) -> dict[str, str]:
    if not (allow_mock and inbound_headers):
        return {}
    pairs = inbound_headers.multi_items() if hasattr(inbound_headers, "multi_items") else inbound_headers.items()
    buckets: dict[str, list[str]] = {}
    for rk, rv in pairs:
        lk = str(rk).strip().lower()
        if lk not in ("x-mock-org", "x-mock-scenario") or rv is None:
            continue
        val = str(rv).strip(" \t")
        if not val:
            continue
        canon = "X-Mock-Org" if lk == "x-mock-org" else "X-Mock-Scenario"
        _chk_inbound_hdr(canon, val)
        buckets.setdefault(canon, []).append(val)
    resolved: dict[str, str] = {}
    for canon, vals in buckets.items():
        uniq = list(dict.fromkeys(vals))
        if len(uniq) > 1:
            raise OutboundClientError(
                InvalidProtocolPayloadError(
                    f"Duplicate conflicting {canon} headers",
                    code="invalid_header",
                    http_status=400,
                )
            )
        resolved[canon] = uniq[0]
    return resolved


def merge_upstream_headers(
    base_headers: Mapping[str, str],
    extra_headers: Mapping[str, str],
    *,
    inbound_headers: Mapping[str, str] | None = None,
    passthrough_mock_headers: bool | None = None,
    include_anthropic_inbound: bool = True,
) -> dict[str, str]:
    allow_mock = (
        get_settings().passthrough_mock_headers
        if passthrough_mock_headers is None
        else bool(passthrough_mock_headers)
    )
    mock_hdrs = _resolve_mock_headers(inbound_headers, allow_mock)
    merged: dict[str, str] = {}
    key_by_lower: dict[str, str] = {}
    if inbound_headers and include_anthropic_inbound:
        pairs = inbound_headers.multi_items() if hasattr(inbound_headers, "multi_items") else inbound_headers.items()
        for raw_k, raw_v in pairs:
            if raw_v is None:
                continue
            val = str(raw_v).strip()
            lk = str(raw_k).strip().lower()
            if val and lk in ("anthropic-version", "anthropic-beta"):
                _chk_inbound_hdr(lk, val)
                _set_header_ci(merged, key_by_lower, lk, val)
    for mk, mv in mock_hdrs.items():
        _set_header_ci(merged, key_by_lower, mk, mv)
    for layer in (base_headers, extra_headers):
        for raw_k, raw_v in layer.items():
            if raw_v is not None:
                _set_header_ci(merged, key_by_lower, str(raw_k), str(raw_v))
    return merged
