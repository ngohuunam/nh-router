"""[ATOM] L0_foundation/ssrf_ip_policy — Host normalization, IP policy, allowlist matching, and DNS resolution
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: host, IP, allowlist -> Outputs: IPAddr | bool | tuple[IPAddr, ...]
"""
from __future__ import annotations

import ipaddress
import socket
from collections.abc import Iterable

_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
IPAddr = ipaddress.IPv4Address | ipaddress.IPv6Address


class SsrfBlockedError(ValueError):
    """Raised when an outbound URL fails SSRF validation or DNS security policy."""

    def __init__(
        self,
        reason: str,
        *,
        code: str = "ssrf_blocked",
        url: str = "",
        hostname: str = "",
    ) -> None:
        super().__init__(reason)
        self.reason = reason
        self.code = code
        self.url = url
        self.hostname = hostname


def _unwrap_ip(ip: IPAddr) -> IPAddr:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def _parse_ip_literal(host: str) -> IPAddr | None:
    try:
        return _unwrap_ip(ipaddress.ip_address(host))
    except ValueError:
        if ":" not in host:
            try:
                return ipaddress.IPv4Address(socket.inet_aton(host))
            except OSError:
                return None
    return None


def _normalize_host(raw_host: str, *, url: str) -> str:
    if not raw_host:
        raise SsrfBlockedError("Missing hostname", code="missing_host", url=url)
    if "%" in raw_host or "\\" in raw_host or any(c.isspace() for c in raw_host):
        raise SsrfBlockedError("Malformed hostname", code="invalid_url", url=url)
    if ":" in raw_host:
        if raw_host.endswith(".") or ".." in raw_host:
            raise SsrfBlockedError("Malformed IPv6 hostname", code="invalid_url", url=url)
        return raw_host.lower()
    try:
        ascii_host = raw_host.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise SsrfBlockedError("Invalid IDNA hostname", code="invalid_url", url=url) from exc
    if ".." in ascii_host or ascii_host.startswith("."):
        raise SsrfBlockedError("Malformed hostname", code="invalid_url", url=url)
    ascii_host = ascii_host[:-1] if ascii_host.endswith(".") else ascii_host
    invalid_chars = "%" in ascii_host or "\\" in ascii_host or any(c.isspace() for c in ascii_host)
    if not ascii_host or "" in ascii_host.split(".") or invalid_chars:
        raise SsrfBlockedError("Invalid normalized hostname", code="invalid_url", url=url)
    return ascii_host


def _parse_allowlist(entries: Iterable[str]) -> tuple[tuple[str, int | None], ...]:
    parsed: list[tuple[str, int | None]] = []
    for raw in entries:
        item = raw.strip().lower()
        if not item:
            continue
        port: int | None = None
        host = item
        if item.startswith("["):
            end = item.find("]")
            if end == -1:
                continue
            host, rest = item[1:end], item[end + 1 :]
            if rest:
                valid_port = (
                    rest.startswith(":")
                    and rest[1:].isascii()
                    and rest[1:].isdigit()
                    and 1 <= int(rest[1:]) <= 65535
                )
                if not valid_port:
                    continue
                port = int(rest[1:])
        elif item.count(":") == 1:
            h_part, p_part = item.split(":", 1)
            if not (p_part.isascii() and p_part.isdigit() and 1 <= int(p_part) <= 65535):
                continue
            host, port = h_part, int(p_part)
        try:
            norm = _normalize_host(host, url=item)
        except SsrfBlockedError:
            continue
        ip_lit = _parse_ip_literal(norm)
        if ip_lit is not None:
            norm = str(_unwrap_ip(ip_lit))
        parsed.append((norm, port))
    return tuple(parsed)


def _is_allowlisted(host: str, port: int, allowlist: tuple[tuple[str, int | None], ...]) -> bool:
    return any(h == host and (p is None or p == port) for h, p in allowlist)


def _check_ip_policy(
    ip: IPAddr,
    *,
    url: str,
    hostname: str,
    allow_loopback: bool,
    allowlisted: bool,
) -> None:
    ip = _unwrap_ip(ip)
    if ip.is_unspecified or ip.is_link_local or ip.is_multicast or getattr(ip, "is_site_local", False):
        raise SsrfBlockedError(
            f"Blocked non-routable IP {ip}",
            code="blocked_ip",
            url=url,
            hostname=hostname,
        )
    if ip.is_loopback:
        if not (allow_loopback or allowlisted):
            raise SsrfBlockedError(
                f"Loopback IP {ip} is disabled",
                code="loopback_disabled",
                url=url,
                hostname=hostname,
            )
        return
    if ip.is_reserved:
        raise SsrfBlockedError(
            f"Blocked reserved IP {ip}",
            code="blocked_ip",
            url=url,
            hostname=hostname,
        )
    is_cgnat = isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NET
    if (ip.is_private or not ip.is_global or is_cgnat) and not allowlisted:
        raise SsrfBlockedError(
            f"Blocked private/non-global IP {ip}",
            code="blocked_ip",
            url=url,
            hostname=hostname,
        )


def _resolve_host_ips(host: str, port: int, *, url: str) -> tuple[IPAddr, ...]:
    try:
        infos = socket.getaddrinfo(host, port, socket.AF_UNSPEC, socket.SOCK_STREAM)
    except OSError as exc:
        raise SsrfBlockedError(
            f"DNS failed for {host}",
            code="dns_resolution_failed",
            url=url,
            hostname=host,
        ) from exc
    if not infos:
        raise SsrfBlockedError(
            f"DNS empty for {host}",
            code="dns_resolution_failed",
            url=url,
            hostname=host,
        )
    seen: list[IPAddr] = []
    for info in infos:
        raw_ip = info[4][0].split("%", 1)[0]
        try:
            parsed_ip = _unwrap_ip(ipaddress.ip_address(raw_ip))
        except ValueError as exc:
            raise SsrfBlockedError(
                f"Invalid IP {raw_ip!r}",
                code="dns_resolution_failed",
                url=url,
                hostname=host,
            ) from exc
        if parsed_ip not in seen:
            seen.append(parsed_ip)
    return tuple(seen)


def is_loopback_host(host: str) -> bool:
    """Return True if host is localhost or a loopback IP literal."""
    if not isinstance(host, str):
        return False
    raw = host.strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    if not raw:
        return False
    try:
        clean = _normalize_host(raw, url=host)
    except SsrfBlockedError:
        return False
    if clean == "localhost" or clean.endswith(".localhost"):
        return True
    ip = _parse_ip_literal(clean)
    return bool(ip is not None and ip.is_loopback)
