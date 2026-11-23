"""[ATOM] L0_foundation/ssrf_net_guard — SSRF outbound URL guard and validation facade
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: url, resolve_dns, allow_loopback, allowed_hosts -> Outputs: OutboundTarget | str
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from app.config import get_settings

from app.atoms.L0_foundation.ssrf_ip_policy import (
    IPAddr,
    SsrfBlockedError,
    _check_ip_policy,
    _is_allowlisted,
    _normalize_host,
    _parse_allowlist,
    _parse_ip_literal,
    _resolve_host_ips,
    is_loopback_host,
)

SAFE_HTTP_FOLLOW_REDIRECTS = False
_ALLOWED_SCHEMES = frozenset({"http", "https"})
_ALWAYS_BLOCKED_HOSTS = frozenset({"metadata.google.internal", "metadata.goog", "metadata", "instance-data"})


@dataclass(frozen=True)
class OutboundTarget:
    url: str
    scheme: str
    hostname: str
    port: int
    resolved_ips: tuple[str, ...]
    is_loopback: bool


def inspect_outbound_url(
    url: str,
    *,
    resolve_dns: bool = True,
    allow_loopback: bool | None = None,
    allowed_hosts: Iterable[str] | None = None,
) -> OutboundTarget:
    """Validate and normalize an outbound HTTP(S) URL against SSRF rules."""
    if not isinstance(url, str) or not url:
        raise SsrfBlockedError("URL must be a non-empty string", code="invalid_url")
    if any(ord(c) < 0x20 or ord(c) == 0x7F or c.isspace() for c in url) or "\\" in url:
        raise SsrfBlockedError("URL contains forbidden chars/whitespace", code="invalid_url", url=url)
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise SsrfBlockedError("Malformed URL", code="invalid_url", url=url) from exc
    scheme = parsed.scheme.lower()
    if scheme not in _ALLOWED_SCHEMES:
        raise SsrfBlockedError(f"Blocked URL scheme: {parsed.scheme!r}", code="blocked_scheme", url=url)
    if parsed.fragment or "#" in url:
        raise SsrfBlockedError("URL fragments are not allowed", code="invalid_url", url=url)
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise SsrfBlockedError("URL userinfo is forbidden", code="userinfo_forbidden", url=url)
    try:
        explicit_port = parsed.port
        raw_hostname = parsed.hostname
    except ValueError as exc:
        raise SsrfBlockedError("Malformed URL host or port", code="invalid_url", url=url) from exc
    if explicit_port is not None and not (1 <= explicit_port <= 65535):
        raise SsrfBlockedError("Port out of range 1..65535", code="invalid_url", url=url)
    port = explicit_port if explicit_port is not None else (443 if scheme == "https" else 80)
    if not raw_hostname:
        raise SsrfBlockedError("URL missing hostname", code="missing_host", url=url)
    host = _normalize_host(raw_hostname, url=url)
    if host in _ALWAYS_BLOCKED_HOSTS:
        raise SsrfBlockedError(f"Blocked metadata host {host}", code="blocked_host", url=url, hostname=host)

    settings = get_settings() if (allow_loopback is None or allowed_hosts is None) else None
    if allow_loopback is None:
        eff_loopback = settings.allow_loopback_upstream  # type: ignore[union-attr]
    else:
        eff_loopback = bool(allow_loopback)
    if allowed_hosts is None:
        raw_allowlist = settings.allowed_local_upstream_hosts  # type: ignore[union-attr]
    else:
        raw_allowlist = allowed_hosts
    allowlist = _parse_allowlist(raw_allowlist)

    ip_lit = _parse_ip_literal(host)
    if ip_lit is not None:
        canonical_host = f"[{ip_lit}]" if ip_lit.version == 6 else str(ip_lit)
        allowlisted = _is_allowlisted(str(ip_lit), port, allowlist) or _is_allowlisted(host, port, allowlist)
        _check_ip_policy(
            ip_lit,
            url=url,
            hostname=canonical_host,
            allow_loopback=eff_loopback,
            allowlisted=allowlisted,
        )
        netloc = f"{canonical_host}:{explicit_port}" if explicit_port is not None else canonical_host
        norm_url = urlunsplit((scheme, netloc, parsed.path, parsed.query, ""))
        return OutboundTarget(norm_url, scheme, canonical_host, port, (str(ip_lit),), ip_lit.is_loopback)

    allowlisted = _is_allowlisted(host, port, allowlist)
    is_loopback = host == "localhost" or host.endswith(".localhost")
    if is_loopback and not (eff_loopback or allowlisted):
        raise SsrfBlockedError(f"Loopback host {host} is disabled", code="loopback_disabled", url=url, hostname=host)
    resolved: tuple[IPAddr, ...] = ()
    if resolve_dns:
        resolved = _resolve_host_ips(host, port, url=url)
        for ip in resolved:
            _check_ip_policy(ip, url=url, hostname=host, allow_loopback=eff_loopback, allowlisted=allowlisted)
        is_loopback = is_loopback or any(ip.is_loopback for ip in resolved)
    netloc = f"{host}:{explicit_port}" if explicit_port is not None else host
    norm_url = urlunsplit((scheme, netloc, parsed.path, parsed.query, ""))
    return OutboundTarget(norm_url, scheme, host, port, tuple(str(ip) for ip in resolved), is_loopback)


def validate_outbound_url(
    url: str,
    *,
    resolve_dns: bool = True,
    allow_loopback: bool | None = None,
    allowed_hosts: Iterable[str] | None = None,
) -> str:
    """Validate an outbound URL and return its normalized canonical string."""
    target = inspect_outbound_url(
        url,
        resolve_dns=resolve_dns,
        allow_loopback=allow_loopback,
        allowed_hosts=allowed_hosts,
    )
    return target.url


def validate_provider_base_url(
    url: str,
    *,
    resolve_dns: bool = False,
    allow_loopback: bool | None = None,
    allowed_hosts: Iterable[str] | None = None,
) -> str:
    """Validate a provider base_url during catalog save (defaults to resolve_dns=False)."""
    return validate_outbound_url(
        url,
        resolve_dns=resolve_dns,
        allow_loopback=allow_loopback,
        allowed_hosts=allowed_hosts,
    )
