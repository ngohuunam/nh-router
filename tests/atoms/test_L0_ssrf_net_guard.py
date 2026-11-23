"""Unit tests for L0_foundation/ssrf_net_guard."""
from __future__ import annotations

import socket
import pytest

from app.atoms.L0_foundation.ssrf_net_guard import (
    SAFE_HTTP_FOLLOW_REDIRECTS,
    OutboundTarget,
    SsrfBlockedError,
    inspect_outbound_url,
    is_loopback_host,
    validate_outbound_url,
    validate_provider_base_url,
)


def _clear_ssrf_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "NH_ALLOW_LOOPBACK_UPSTREAM",
        "ALLOW_LOOPBACK_UPSTREAM",
        "ALLOW_INSECURE_LOCAL_UPSTREAM",
        "ALLOWED_LOCAL_UPSTREAM_HOSTS",
    ):
        monkeypatch.delenv(var, raising=False)


def test_valid_public_urls_and_normalization(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ssrf_env(monkeypatch)
    assert SAFE_HTTP_FOLLOW_REDIRECTS is False

    # Offline catalog validation should not invoke DNS
    def _fail_dns(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("DNS should not be called when resolve_dns=False")

    monkeypatch.setattr(socket, "getaddrinfo", _fail_dns)
    assert validate_provider_base_url("HTTPS://API.OPENAI.COM./v1") == "https://api.openai.com/v1"
    assert validate_outbound_url("http://8.8.8.8:8080/v1?api-version=1", resolve_dns=False) == "http://8.8.8.8:8080/v1?api-version=1"
    assert validate_outbound_url("https://[2606:4700:4700::1111]/v1", resolve_dns=False) == "https://[2606:4700:4700::1111]/v1"


def test_blocks_non_http_schemes_and_malformed_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ssrf_env(monkeypatch)
    bad_urls = [
        "",
        "   ",
        "//8.8.8.8/v1",
        "file:///etc/passwd",
        "ftp://1.1.1.1/file",
        "gopher://127.0.0.1:6379/_INFO",
        "javascript:alert(1)",
        "http://8.8.8.8:99999/v1",
        "http://8.8.8.8:0/v1",
        "https://8.8.8.8/v1#@169.254.169.254",
        "http://127.0.0.1\t/v1",
        "http://127.0.0.1\n/v1",
        "http://local%68ost/v1",
    ]
    for bad in bad_urls:
        with pytest.raises(SsrfBlockedError):
            validate_outbound_url(bad, resolve_dns=False)


def test_blocks_userinfo_and_backslash_tricks(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ssrf_env(monkeypatch)
    tricky = [
        "http://user:pass@8.8.8.8/v1",
        "https://api.openai.com@169.254.169.254/latest",
        r"https://api.openai.com\@127.0.0.1/v1",
        r"https://127.0.0.1\@api.openai.com/v1",
    ]
    for url in tricky:
        with pytest.raises(SsrfBlockedError):
            validate_outbound_url(url, resolve_dns=False)


def test_blocks_private_link_local_cgnat_multicast_reserved(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ssrf_env(monkeypatch)
    blocked = [
        "http://169.254.169.254/latest/meta-data/",
        "http://0.0.0.0/v1",
        "http://[::]/v1",
        "http://[fe80::1]/v1",
        "http://[fe80::1%25eth0]/v1",
        "http://10.0.0.1/v1",
        "http://172.16.0.1/v1",
        "http://192.168.1.1/v1",
        "http://[fc00::1]/v1",
        "http://[fd12:3456::1]/v1",
        "http://100.64.0.1/v1",
        "http://224.0.0.1/v1",
        "http://[ff02::1]/v1",
        "http://240.0.0.1/v1",
        "http://192.0.2.1/v1",
        "http://[64:ff9b::169.254.169.254]/v1",
        "http://[::169.254.169.254]/v1",
        "http://metadata.google.internal/computeMetadata/v1/",
    ]
    for url in blocked:
        with pytest.raises(SsrfBlockedError):
            validate_outbound_url(url, resolve_dns=False)


def test_normalizes_and_blocks_obfuscated_and_ipv4_mapped_ips(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ssrf_env(monkeypatch)
    obfuscated = [
        "http://[::ffff:127.0.0.1]/v1",
        "http://[::ffff:169.254.169.254]/v1",
        "http://[::ffff:10.0.0.1]/v1",
        "http://[::ffff:0.0.0.0]/v1",
        "http://2130706433/v1",
        "http://2852039166/v1",
        "http://0177.0.0.1/v1",
        "http://0x7f.0.0.1/v1",
        "http://0x7f000001/v1",
        "http://127.1/v1",
        "http://0/v1",
        "http://\u24db\u24de\u24d2\u24d0\u24db\u24d7\u24de\u24e2\u24e3/v1",
    ]
    for url in obfuscated:
        with pytest.raises(SsrfBlockedError):
            validate_outbound_url(url, resolve_dns=False)


def test_loopback_policy_with_env_and_explicit_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ssrf_env(monkeypatch)
    for url in (
        "http://127.0.0.1:8080/v1",
        "http://localhost:8080/v1",
        "http://[::1]:8080/v1",
        "http://[0:0:0:0:0:0:0:1]:8080/v1",
        "http://[::ffff:127.0.0.1]:8080/v1",
    ):
        with pytest.raises(SsrfBlockedError) as exc_info:
            validate_outbound_url(url, resolve_dns=False)
        assert exc_info.value.code == "loopback_disabled"

    for env_var in ("NH_ALLOW_LOOPBACK_UPSTREAM", "ALLOW_LOOPBACK_UPSTREAM", "ALLOW_INSECURE_LOCAL_UPSTREAM"):
        _clear_ssrf_env(monkeypatch)
        monkeypatch.setenv(env_var, "1")
        assert validate_outbound_url("http://127.0.0.1:8080/v1", resolve_dns=False) == "http://127.0.0.1:8080/v1"
        assert validate_outbound_url("http://2130706433:8080/v1", resolve_dns=False) == "http://127.0.0.1:8080/v1"
        assert validate_outbound_url("http://[::ffff:127.0.0.1]:8080/v1", resolve_dns=False) == "http://127.0.0.1:8080/v1"
        assert validate_outbound_url("http://[::1]:8080/v1", resolve_dns=False) == "http://[::1]:8080/v1"

        # Enabling loopback MUST NOT unlock metadata, unspecified, private LAN, CGNAT, or file://
        for still_blocked in (
            "http://169.254.169.254/latest",
            "http://0.0.0.0/v1",
            "http://[::]/v1",
            "http://[fe80::1]/v1",
            "http://10.0.0.1/v1",
            "http://192.168.1.1/v1",
            "http://100.64.0.1/v1",
            "file:///etc/passwd",
        ):
            with pytest.raises(SsrfBlockedError):
                validate_outbound_url(still_blocked, resolve_dns=False)


def test_allowed_local_upstream_hosts_env(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ssrf_env(monkeypatch)
    monkeypatch.setenv("ALLOWED_LOCAL_UPSTREAM_HOSTS", "ollama.local,127.0.0.1:11434")

    assert validate_outbound_url("http://127.0.0.1:11434/v1", resolve_dns=False) == "http://127.0.0.1:11434/v1"
    with pytest.raises(SsrfBlockedError):
        validate_outbound_url("http://127.0.0.1:8000/v1", resolve_dns=False)

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.50", port))],
    )
    target = inspect_outbound_url("http://ollama.local:11434/v1", resolve_dns=True)
    assert isinstance(target, OutboundTarget)
    assert target.resolved_ips == ("192.168.1.50",)

    # Even allowlisted host MUST still fail if DNS returns link-local or unspecified
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", port))],
    )
    with pytest.raises(SsrfBlockedError):
        inspect_outbound_url("http://ollama.local:11434/v1", resolve_dns=True)


def test_dns_resolution_multi_record_and_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ssrf_env(monkeypatch)
    assert is_loopback_host("localhost") is True
    assert is_loopback_host("sub.localhost") is True
    assert is_loopback_host("127.0.0.1") is True
    assert is_loopback_host("::1") is True
    assert is_loopback_host("8.8.8.8") is False

    # Public multi-record succeeds
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, *a, **kw: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port)),
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2606:2800:220:1:248:1893:25c8:1946", port, 0, 0)),
        ],
    )
    target = inspect_outbound_url("https://api.openai.com/v1", resolve_dns=True)
    assert target.is_loopback is False
    assert "93.184.216.34" in target.resolved_ips

    # Mixed public + private/metadata record MUST block (DNS rebinding protection)
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, *a, **kw: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", port)),
        ],
    )
    with pytest.raises(SsrfBlockedError) as exc_rebinding:
        inspect_outbound_url("https://api.openai.com/v1", resolve_dns=True)
    assert exc_rebinding.value.code == "blocked_ip"

    # DNS failure fails closed with dns_resolution_failed
    def _raise_gaierror(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise socket.gaierror("Name or service not known")

    monkeypatch.setattr(socket, "getaddrinfo", _raise_gaierror)
    with pytest.raises(SsrfBlockedError) as exc_dns:
        inspect_outbound_url("https://nonexistent.invalid/v1", resolve_dns=True)
    assert isinstance(exc_dns.value, ValueError)
    assert exc_dns.value.code == "dns_resolution_failed"


def test_idna_unicode_trailing_dot_malformed_ipv6_and_canonical_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ssrf_env(monkeypatch)

    # IDNA Unicode trailing dots (\uff0e, \u3002, \uff61) must normalize BEFORE dot stripping
    unicode_dot_blocked = [
        "http://127\uff0e0\uff0e0\uff0e1\uff0e/v1",
        "http://169\uff0e254\uff0e169\uff0e254\uff0e/latest",
        "http://localhost\uff0e/v1",
        "http://localhost\u3002/v1",
        "http://localhost\uff61/v1",
        "http://metadata\uff0egoogle\uff0einternal\uff0e/latest",
    ]
    for url in unicode_dot_blocked:
        with pytest.raises(SsrfBlockedError):
            validate_provider_base_url(url)

    assert is_loopback_host("localhost\uff0e") is True
    assert is_loopback_host("localhost\u3002") is True
    assert is_loopback_host("localhost\uff61") is True
    assert is_loopback_host("127\uff0e0\uff0e0\uff0e1\uff0e") is True
    assert is_loopback_host("localhost..") is False

    # Even with allow_loopback=True, Unicode-dot metadata IP/host remains blocked, while 127.x normalizes cleanly
    assert validate_outbound_url("http://127\uff0e0\uff0e0\uff0e1\uff0e/v1", resolve_dns=False, allow_loopback=True) == "http://127.0.0.1/v1"
    with pytest.raises(SsrfBlockedError):
        validate_outbound_url("http://169\uff0e254\uff0e169\uff0e254\uff0e/latest", resolve_dns=False, allow_loopback=True)

    # Malformed bracketed IPv6 URLs must raise SsrfBlockedError(code="invalid_url"), not raw ValueError
    for bad_v6 in (
        "http://[::1]./v1",
        "http://[::1/v1",
        "http://[invalid]/v1",
        "http://[invalid:ipv6]/v1",
        "http://[127.0.0.1]/v1",
        "http://[::1]extra/v1",
    ):
        with pytest.raises(SsrfBlockedError) as exc_v6:
            validate_outbound_url(bad_v6, resolve_dns=False)
        assert exc_v6.value.code == "invalid_url"

    # Canonicalize IPv4/IPv6 literals in allowlist
    monkeypatch.setenv("ALLOWED_LOCAL_UPSTREAM_HOSTS", "[0:0:0:0:0:0:0:1]:8080,[::ffff:127.0.0.1]:9090")
    assert validate_outbound_url("http://[::1]:8080/v1", resolve_dns=False) == "http://[::1]:8080/v1"
    assert validate_outbound_url("http://127.0.0.1:9090/v1", resolve_dns=False) == "http://127.0.0.1:9090/v1"


def test_malformed_allowlist_entries_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_ssrf_env(monkeypatch)
    bad_v6_entries = ["[::1]:abc", "[::1]extra", "[::1]:8080/v1", "[::1]:0", "[::1]:65536", "[::1]:", "[::1"]
    for entry in bad_v6_entries:
        with pytest.raises(SsrfBlockedError) as exc:
            validate_outbound_url("http://[::1]:8080/v1", resolve_dns=False, allowed_hosts=[entry])
        assert exc.value.code == "loopback_disabled"
    with pytest.raises(SsrfBlockedError) as exc_all:
        validate_outbound_url("http://[::1]:8080/v1", resolve_dns=False, allowed_hosts=bad_v6_entries)
    assert exc_all.value.code == "loopback_disabled"

    bad_v4_entries = ["127.0.0.1:0", "127.0.0.1:65536", "127.0.0.1:abc", "127.0.0.1:8080/v1", "127.0.0.1:"]
    for entry in bad_v4_entries:
        with pytest.raises(SsrfBlockedError) as exc:
            validate_outbound_url("http://127.0.0.1:8080/v1", resolve_dns=False, allowed_hosts=[entry])
        assert exc.value.code == "loopback_disabled"

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.50", port))],
    )
    for bad_host in ("ollama.local:0", "ollama.local:65536", "ollama.local:8080/v1"):
        with pytest.raises(SsrfBlockedError) as exc_dns:
            inspect_outbound_url("http://ollama.local:8080/v1", resolve_dns=True, allowed_hosts=[bad_host])
        assert exc_dns.value.code == "blocked_ip"

    # Boundary valid ports 1 and 65535 work strictly for their exact ports
    boundary_hosts = ["[::1]:1", "[::1]:65535", "127.0.0.1:1", "127.0.0.1:65535"]
    assert validate_outbound_url("http://[::1]:1/v1", resolve_dns=False, allowed_hosts=boundary_hosts) == "http://[::1]:1/v1"
    assert validate_outbound_url("http://[::1]:65535/v1", resolve_dns=False, allowed_hosts=boundary_hosts) == "http://[::1]:65535/v1"
    assert validate_outbound_url("http://127.0.0.1:1/v1", resolve_dns=False, allowed_hosts=boundary_hosts) == "http://127.0.0.1:1/v1"
    assert validate_outbound_url("http://127.0.0.1:65535/v1", resolve_dns=False, allowed_hosts=boundary_hosts) == "http://127.0.0.1:65535/v1"
    with pytest.raises(SsrfBlockedError):
        validate_outbound_url("http://[::1]:8080/v1", resolve_dns=False, allowed_hosts=boundary_hosts)
    with pytest.raises(SsrfBlockedError):
        validate_outbound_url("http://127.0.0.1:8080/v1", resolve_dns=False, allowed_hosts=boundary_hosts)
