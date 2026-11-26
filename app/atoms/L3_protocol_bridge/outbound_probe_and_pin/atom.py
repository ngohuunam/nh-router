"""[ATOM] L3_protocol_bridge/outbound_probe_and_pin — Provider/balance probe builders and SSRF-pinned target args
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: provider, url, headers -> Outputs: probe tuple, PinnedOutboundTarget, pinned args
"""
from __future__ import annotations

import math
import re
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.ssrf_net_guard import (
    SAFE_HTTP_FOLLOW_REDIRECTS,
    OutboundTarget,
    inspect_outbound_url,
)
from app.atoms.L3_protocol_bridge.bridge_client_pool import normalize_provider_protocol
from app.atoms.L3_protocol_bridge.outbound_ua_policy import resolve_probe_user_agent, set_header_ci
from app.atoms.L3_protocol_bridge.outbound_wire_headers import build_auth_headers, extract_provider_headers

MAX_PROBE_BYTES = 5 * 1024 * 1024
_STATIC_PROBE_ENDPOINTS = ("/chat/completions", "/messages", "/responses")
_GEMINI_PROBE_MODEL_RE = re.compile(r"^(.*?/models)/[^/:]+(?::[^/]*)?$")


def build_probe_request(
    prov: Mapping[str, Any],
    secret: str,
    cred_type: str = "api_key",
    *,
    require_secret: bool = True,
) -> tuple[str, dict[str, str]]:
    pcaps_raw = prov.get("protocol_capabilities")
    proto = normalize_provider_protocol(str(prov.get("protocol") or ""), pcaps_raw)
    pcaps = pcaps_raw if isinstance(pcaps_raw, Mapping) else {}
    sp = urlsplit(str(prov["base_url"]).strip())
    p = sp.path.rstrip("/")
    if proto == "gemini_v1beta":
        if p.endswith("/models"):
            np = p
        elif p.endswith("/v1beta"):
            np = f"{p}/models"
        elif (gm := _GEMINI_PROBE_MODEL_RE.match(p)) is not None:
            np = gm.group(1)
        else:
            np = f"{p}/v1beta/models"
    else:
        matched_ep = next((ep for ep in _STATIC_PROBE_ENDPOINTS if p.endswith(ep)), "")
        if matched_ep:
            np = f"{p[:-len(matched_ep)]}/models"
        elif p.endswith("/models"):
            np = p
        elif p.endswith("/v1"):
            np = f"{p}/models"
        else:
            np = f"{p}/v1/models"
    hdrs: dict[str, str] = {}
    key_by_lower: dict[str, str] = {}
    for rk, rv in extract_provider_headers(prov).items():
        set_header_ci(hdrs, key_by_lower, rk, rv)
    if (probe_ua := resolve_probe_user_agent(prov)):
        set_header_ci(hdrs, key_by_lower, "User-Agent", probe_ua)
    if require_secret or str(secret or "").strip():
        auth_hdrs = build_auth_headers(
            proto,
            secret,
            auth_mode=str(prov.get("auth_mode") or "api_key"),
            cred_type=cred_type,
        )
        for rk, rv in auth_hdrs.items():
            set_header_ci(hdrs, key_by_lower, rk, rv)
    if proto == "anthropic":
        set_header_ci(hdrs, key_by_lower, "anthropic-version", str(pcaps.get("anthropic_api_version") or "2023-06-01"))
    return urlunsplit((sp.scheme, sp.netloc, np, sp.query, "")), hdrs


def extract_probe_models(body: Any) -> list[str]:
    if isinstance(body, Mapping):
        raw_d, raw_m = body.get("data"), body.get("models")
        items: Any = raw_d if isinstance(raw_d, list) else (raw_m if isinstance(raw_m, list) else [])
    else:
        items = body if isinstance(body, list) else []
    names: list[str] = []
    for x in items:
        if isinstance(x, Mapping):
            raw_id, raw_name = x.get("id"), x.get("name")
            n = raw_id.strip() if isinstance(raw_id, str) and raw_id.strip() else (
                raw_name.strip().removeprefix("models/") if isinstance(raw_name, str) and raw_name.strip() else ""
            )
        elif isinstance(x, str):
            n = x.strip()
        else:
            continue
        if n:
            names.append(n)
    return list(dict.fromkeys(names))


def resolve_balance_probe_target(
    base_url: str,
    bpath: str,
    probe_hdrs: Mapping[str, str],
) -> tuple[str, dict[str, str]]:
    bp = str(bpath or "").strip()
    if bp.startswith("//"):
        raise ValueError("balance_api_path must not be protocol-relative ('//...')")
    sp = urlsplit(str(base_url).strip())
    if bp.startswith("/"):
        burl = urljoin(f"{sp.scheme}://{sp.netloc}", bp)
    else:
        burl = urljoin(str(base_url).rstrip("/") + "/", bp)
    bsp = urlsplit(burl)
    same_origin = (bsp.scheme.lower(), bsp.netloc.lower()) == (sp.scheme.lower(), sp.netloc.lower())
    return burl, (dict(probe_hdrs) if same_origin else {})


def extract_balance_vnd(body: Any) -> float | None:
    if isinstance(body, Mapping):
        for bk in ("balance_vnd", "available_vnd", "balance", "total_available", "credits"):
            bv = body.get(bk)
            if not isinstance(bv, bool) and isinstance(bv, (int, float)):
                val = float(bv)
                if math.isfinite(val):
                    return val
    return None


@dataclass(frozen=True, slots=True)
class PinnedOutboundTarget:
    target: OutboundTarget
    canonical_url: str
    pinned_url: str
    host_header: str
    sni_hostname: str | None


def prepare_pinned_target(
    url: str,
    *,
    resolve_dns: bool = True,
    allow_loopback: bool | None = None,
    allowed_hosts: Iterable[str] | None = None,
) -> PinnedOutboundTarget:
    tgt = inspect_outbound_url(url, resolve_dns=resolve_dns, allow_loopback=allow_loopback, allowed_hosts=allowed_hosts)
    parts = urlsplit(tgt.url)
    is_literal_ip = tgt.hostname.startswith("[") or (
        len(tgt.resolved_ips) == 1 and tgt.hostname == tgt.resolved_ips[0]
    )
    if not is_literal_ip and tgt.resolved_ips:
        ip = tgt.resolved_ips[0]
        ip_host = f"[{ip}]" if ":" in ip else ip
        p_netloc = f"{ip_host}:{parts.port}" if parts.port is not None else ip_host
        pinned_url = urlunsplit((parts.scheme, p_netloc, parts.path, parts.query, ""))
        return PinnedOutboundTarget(
            tgt,
            tgt.url,
            pinned_url,
            parts.netloc,
            tgt.hostname if tgt.scheme == "https" else None,
        )
    return PinnedOutboundTarget(tgt, tgt.url, tgt.url, parts.netloc, None)


def build_pinned_request_args(
    pinned: PinnedOutboundTarget,
    headers: Mapping[str, str],
    *,
    http_client: httpx.AsyncClient | httpx.Client | None = None,
    pin_dns_ip: bool | None = None,
) -> tuple[str, dict[str, str], dict[str, Any] | None]:
    if pin_dns_ip is None:
        use_pin = isinstance(getattr(http_client, "_transport", None), (httpx.AsyncHTTPTransport, httpx.HTTPTransport)) and not getattr(
            http_client, "_mounts", None
        )
    else:
        use_pin = bool(pin_dns_ip)
    out = dict(headers)
    if use_pin and pinned.pinned_url != pinned.canonical_url:
        for hk in [k for k in out if k.lower() == "host"]:
            out.pop(hk, None)
        out["Host"] = pinned.host_header
        if pinned.sni_hostname:
            for ck in [k for k in out if k.lower() == "connection"]:
                out.pop(ck, None)
            out["Connection"] = "close"
        ext = {"sni_hostname": pinned.sni_hostname} if pinned.sni_hostname else None
        return pinned.pinned_url, out, ext
    return pinned.canonical_url, out, None


def validate_probe_timeout(raw: Any) -> float:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError("Timeout must be a finite number in (0, 300]")
    val = float(raw)
    if not math.isfinite(val) or val <= 0.0 or val > 300.0:
        raise ValueError("Timeout must be a finite number in (0, 300]")
    return val


def probe_target_sync(
    url: str,
    hdrs: Mapping[str, str],
    timeout_s: float,
    secret: str,
    *,
    max_bytes: int = MAX_PROBE_BYTES,
) -> tuple[Any, float]:
    eff_t = validate_probe_timeout(timeout_s)
    pinned = prepare_pinned_target(url, resolve_dns=True)
    secrets = (secret,) if secret else ()
    t0 = time.perf_counter()
    with httpx.Client(follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS, trust_env=False, timeout=eff_t) as client:
        s_url, s_hdrs, ext = build_pinned_request_args(pinned, hdrs, http_client=client)
        req = client.build_request("GET", s_url, headers=s_hdrs, extensions=ext)
        resp = client.send(req, stream=True, follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS)
        try:
            buf = bytearray()
            for chunk in resp.iter_bytes():
                buf.extend(chunk)
                if len(buf) > max_bytes:
                    raise ValueError(f"Probe response exceeds {max_bytes} byte limit")
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            text = bytes(buf).decode(resp.encoding or "utf-8", errors="replace")
            if resp.status_code >= 300:
                scrubbed = redact_secrets(text, known_secrets=secrets)
                raise httpx.HTTPStatusError(f"HTTP {resp.status_code}: {scrubbed[:300]}", request=req, response=resp)
            try:
                import json as _json
                return _json.loads(text), ms
            except ValueError:
                return {}, ms
        finally:
            resp.close()
