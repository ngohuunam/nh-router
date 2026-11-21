"""[ATOM] db/db_atoms/ssrf_outbound_guard — Kiểm tra outbound URL chống SSRF & DNS rebinding.
CLI: internal (via provider test/probe/proxy) | Tool: none | Spec: BACKEND-PLAN.md §2.1 (BR-03)
Tx: none | Inputs: (url, allow_insecure_local, allowed_local_hosts) -> Outputs: str"""
from __future__ import annotations

import ipaddress
import os
import socket
from urllib.parse import urlparse


def _is_disallowed_ip(ip_str: str) -> bool:
    addr = ipaddress.ip_address(ip_str)
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_outbound_url(
    url: str,
    allow_insecure_local: bool | None = None,
    allowed_local_hosts: tuple[str, ...] | None = None,
    resolve_dns: bool = True,
) -> str:
    """Xác thực URL rời máy chủ: chặn private/loopback/link-local/metadata IP trừ whitelist."""
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if not parsed.scheme or not parsed.hostname:
        raise ValueError("URL không hợp lệ: thiếu scheme hoặc hostname")

    allow_http = (
        allow_insecure_local
        if allow_insecure_local is not None
        else os.environ.get("ALLOW_INSECURE_LOCAL_UPSTREAM", "false").lower() == "true"
    )
    allowed_hosts = (
        allowed_local_hosts
        if allowed_local_hosts is not None
        else tuple(
            h.strip().lower()
            for h in os.environ.get("ALLOWED_LOCAL_UPSTREAM_HOSTS", "").split(",")
            if h.strip()
        )
    )

    scheme = parsed.scheme.lower()
    if scheme == "https":
        pass
    elif scheme == "http" and allow_http:
        pass
    else:
        raise ValueError(f"Scheme '{scheme}' không được phép cho outbound URL")

    host = parsed.hostname.lower()
    if host in allowed_hosts:
        return cleaned

    try:
        ip_obj = ipaddress.ip_address(host)
        resolved_ips = [str(ip_obj)]
    except ValueError:
        if not resolve_dns:
            if host in ("localhost", "localhost.localdomain"):
                raise ValueError(f"SSRF bị chặn: host nội bộ '{host}'")
            return cleaned
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if scheme == "https" else 80))
            resolved_ips = [info[4][0] for info in infos]
        except socket.gaierror as exc:
            raise ValueError(f"Không phân giải được DNS cho host '{host}'") from exc

    for ip_str in resolved_ips:
        if _is_disallowed_ip(ip_str):
            raise ValueError(f"SSRF bị chặn: địa chỉ IP nội bộ/private '{ip_str}' của host '{host}'")

    return cleaned
