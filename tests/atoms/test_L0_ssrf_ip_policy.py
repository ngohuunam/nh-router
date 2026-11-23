"""Unit tests for L0_foundation/ssrf_ip_policy."""
from __future__ import annotations

import ipaddress
import socket

import pytest

from app.atoms.L0_foundation.ssrf_ip_policy import (
    SsrfBlockedError,
    _check_ip_policy,
    _is_allowlisted,
    _normalize_host,
    _parse_allowlist,
    _parse_ip_literal,
    _resolve_host_ips,
    is_loopback_host,
)


def test_normalize_host_and_allowlist_fail_closed() -> None:
    assert _normalize_host("Example.COM.", url="https://Example.COM.") == "example.com"
    with pytest.raises(SsrfBlockedError) as exc_info:
        _normalize_host("bad..host", url="https://bad..host")
    assert exc_info.value.code == "invalid_url"

    parsed = _parse_allowlist(["127.0.0.1:8080", "[::1]:9000", "bad:99999", "[missing"])
    assert parsed == (("127.0.0.1", 8080), ("::1", 9000))
    assert _is_allowlisted("127.0.0.1", 8080, parsed) is True
    assert _is_allowlisted("127.0.0.1", 8081, parsed) is False


def test_check_ip_policy_and_loopback_host_and_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    assert is_loopback_host("api.localhost") is True
    assert is_loopback_host("[::1]") is True
    assert is_loopback_host("8.8.8.8") is False

    cgnat = _parse_ip_literal("100.64.0.1")
    assert cgnat == ipaddress.IPv4Address("100.64.0.1")
    with pytest.raises(SsrfBlockedError) as exc_info:
        _check_ip_policy(cgnat, url="http://100.64.0.1", hostname="100.64.0.1", allow_loopback=True, allowlisted=False)
    assert exc_info.value.code == "blocked_ip"

    # Link-local remains blocked even when allowlisted=True
    with pytest.raises(SsrfBlockedError):
        _check_ip_policy(
            ipaddress.IPv4Address("169.254.169.254"),
            url="http://169.254.169.254",
            hostname="169.254.169.254",
            allow_loopback=True,
            allowlisted=True,
        )

    def _fake_getaddrinfo(host: str, port: int, family: int, socktype: int):
        return [(socket.AF_INET, socktype, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    ips = _resolve_host_ips("example.com", 443, url="https://example.com")
    assert ips == (ipaddress.IPv4Address("93.184.216.34"),)
