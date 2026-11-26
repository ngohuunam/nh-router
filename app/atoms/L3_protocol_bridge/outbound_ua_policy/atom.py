"""[ATOM] L3_protocol_bridge/outbound_ua_policy — Provider/hook 3-mode User-Agent policy and outbound header sanitization
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: provider, inbound_headers, hook UA/headers -> Outputs: resolved UA str, sanitized headers dict
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

UA_MODES = ("passthrough", "fallback", "override")
RAW_SDK_UA_SUBSTRINGS = (
    "python-httpx",
    "openai/python",
    "openai-python",
    "python-requests",
    "curl",
    "axios",
    "node-fetch",
    "go-http-client",
    "undici",
    "aiohttp",
)
HDR_TOKEN_RE = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
_HDR_TOKEN_RE = HDR_TOKEN_RE
AUTH_HEADER_KEYS = frozenset({"authorization", "x-api-key", "x-goog-api-key"})
STRIP_OUTBOUND_HDRS = AUTH_HEADER_KEYS | frozenset(
    {
        "host",
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "content-length",
        "x-auth-token",
        "anthropic-api-key",
        "openai-api-key",
    }
)
_STRIP_PROV_HDRS = STRIP_OUTBOUND_HDRS


def val(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    return obj.get(name, default) if isinstance(obj, Mapping) else getattr(obj, name, default)


def is_clean_ascii(text: str) -> bool:
    return not any(ord(c) < 32 or ord(c) >= 127 for c in text)


def set_header_ci(merged: dict[str, str], key_by_lower: dict[str, str], raw_k: str, raw_v: str) -> None:
    lk = raw_k.lower()
    if lk == "anthropic-beta":
        old_key = key_by_lower.get(lk)
        existing = merged.pop(old_key, "") if old_key is not None else ""
        deduped = list(
            dict.fromkeys(t.strip() for part in (existing, raw_v) for t in str(part).split(",") if t.strip())
        )
        if deduped:
            key_by_lower[lk] = raw_k
            merged[raw_k] = ",".join(deduped)
        else:
            key_by_lower.pop(lk, None)
        return
    if (old_key := key_by_lower.get(lk)) is not None and old_key != raw_k:
        merged.pop(old_key, None)
    key_by_lower[lk] = raw_k
    merged[raw_k] = str(raw_v)


def sanitize_custom_headers(
    raw: Mapping[str, Any] | None,
    *,
    strip_user_agent: bool = False,
) -> dict[str, str]:
    if not isinstance(raw, Mapping):
        return {}
    out: dict[str, str] = {}
    key_by_lower: dict[str, str] = {}
    for rk, rv in raw.items():
        if rv is None:
            continue
        sk = str(rk).strip()
        sv = str(rv)
        lk = sk.lower()
        if not sk or lk in STRIP_OUTBOUND_HDRS or (strip_user_agent and lk == "user-agent"):
            continue
        if not is_clean_ascii(sk) or not HDR_TOKEN_RE.fullmatch(sk) or not is_clean_ascii(sv):
            continue
        if lk == "user-agent":
            sv = sv.strip()
            if not sv:
                continue
        set_header_ci(out, key_by_lower, sk, sv)
    return out


def extract_provider_headers(provider: Any) -> dict[str, str]:
    prov_extra = val(provider, "extra", {})
    if not isinstance(prov_extra, Mapping):
        return {}
    prov_hdrs: dict[str, str] = {}
    prov_keys: dict[str, str] = {}
    for hk in ("extra_headers", "headers"):
        cleaned = sanitize_custom_headers(prov_extra.get(hk))
        for rk, rv in cleaned.items():
            if hk == "extra_headers" or rk.lower() == "anthropic-beta" or rk.lower() not in prov_keys:
                set_header_ci(prov_hdrs, prov_keys, rk, rv)
    return prov_hdrs


def extract_provider_ua_config(provider: Any) -> tuple[str, str]:
    extra = val(provider, "extra", {})
    if not isinstance(extra, Mapping):
        return "passthrough", ""
    raw_mode = extra.get("ua_mode")
    mode = raw_mode.strip().lower() if isinstance(raw_mode, str) else ""
    if mode not in UA_MODES:
        mode = "passthrough"
    raw_ua = extra.get("user_agent")
    ua = raw_ua.strip() if isinstance(raw_ua, str) else ""
    if not ua or not is_clean_ascii(ua):
        ua = ""
    return mode, ua


def extract_inbound_user_agent(inbound_headers: Mapping[str, str] | None) -> str:
    if not inbound_headers:
        return ""
    pairs = inbound_headers.multi_items() if hasattr(inbound_headers, "multi_items") else inbound_headers.items()
    found = ""
    for rk, rv in pairs:
        if rv is None or str(rk).strip().lower() != "user-agent":
            continue
        cand = str(rv).strip()
        if cand and is_clean_ascii(cand):
            found = cand
    return found


def is_raw_sdk_user_agent(user_agent: str | None) -> bool:
    s = str(user_agent or "").strip().lower()
    return bool(s) and any(sub in s for sub in RAW_SDK_UA_SUBSTRINGS)


def _norm_ua_str(raw: str | None) -> str:
    if not isinstance(raw, str):
        return ""
    s = raw.strip()
    return s if s and is_clean_ascii(s) else ""


def resolve_outbound_ua(ua_mode: str | None, configured_ua: str | None, inbound_ua: str | None) -> str:
    mode = ua_mode.strip().lower() if isinstance(ua_mode, str) else ""
    if mode not in UA_MODES:
        mode = "passthrough"
    cfg = _norm_ua_str(configured_ua)
    inb = _norm_ua_str(inbound_ua)
    if mode == "override":
        return cfg or inb
    if mode == "fallback":
        return (cfg or inb) if (not inb or is_raw_sdk_user_agent(inb)) else inb
    return inb or cfg


def resolve_effective_ua_policy(
    *,
    provider: Any = None,
    ua_mode: str | None = None,
    user_agent: str | None = None,
    hook_ua_mode: str | None = None,
    hook_user_agent: str | None = None,
    inbound_headers: Mapping[str, str] | None = None,
) -> str:
    p_mode, p_ua = extract_provider_ua_config(provider)
    raw_exp_m = ua_mode.strip().lower() if isinstance(ua_mode, str) else ""
    exp_mode = raw_exp_m if raw_exp_m in UA_MODES else p_mode
    exp_ua = _norm_ua_str(user_agent) or p_ua
    raw_hk_m = hook_ua_mode.strip().lower() if isinstance(hook_ua_mode, str) else ""
    eff_mode = raw_hk_m if raw_hk_m in UA_MODES else exp_mode
    eff_ua = _norm_ua_str(hook_user_agent) or exp_ua
    return resolve_outbound_ua(eff_mode, eff_ua, extract_inbound_user_agent(inbound_headers))


def resolve_probe_user_agent(provider: Any) -> str:
    return extract_provider_ua_config(provider)[1]


def build_attempt_base_headers(
    *,
    provider: Any = None,
    auth_headers: Mapping[str, str] | None = None,
    extra_base_headers: Mapping[str, str] | None = None,
    inbound_headers: Mapping[str, str] | None = None,
    ua_mode: str | None = None,
    user_agent: str | None = None,
    hook_ua_mode: str | None = None,
    hook_user_agent: str | None = None,
    hook_headers: Mapping[str, Any] | None = None,
) -> dict[str, str]:
    merged: dict[str, str] = {}
    key_by_lower: dict[str, str] = {}
    for rk, rv in extract_provider_headers(provider).items():
        set_header_ci(merged, key_by_lower, rk, rv)
    resolved_ua = resolve_effective_ua_policy(
        provider=provider,
        ua_mode=ua_mode,
        user_agent=user_agent,
        hook_ua_mode=hook_ua_mode,
        hook_user_agent=hook_user_agent,
        inbound_headers=inbound_headers,
    )
    if resolved_ua:
        set_header_ci(merged, key_by_lower, "User-Agent", resolved_ua)
    for rk, rv in sanitize_custom_headers(hook_headers).items():
        set_header_ci(merged, key_by_lower, rk, rv)
    for layer in (extra_base_headers, auth_headers):
        if not layer:
            continue
        for rk, rv in layer.items():
            if rv is not None:
                set_header_ci(merged, key_by_lower, str(rk), str(rv))
    return merged
