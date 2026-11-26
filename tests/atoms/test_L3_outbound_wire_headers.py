"""Unit tests for L3_protocol_bridge/outbound_wire_headers."""
from __future__ import annotations

import pytest

from app.atoms.L0_foundation.crypto_aead import encrypt_secret
from app.atoms.L3_protocol_bridge.outbound_wire_headers import (
    OutboundClientError,
    OutboundCredentialError,
    build_auth_headers,
    build_issuer_id,
    build_upstream_url,
    decrypt_credential_secret,
    merge_upstream_headers,
)


def test_wire_headers_auth_url_and_secret_decrypt() -> None:
    assert build_issuer_id("leg-1", "cred-1") == "leg-1:cred-1"
    with pytest.raises(ValueError):
        build_issuer_id("", "cred-1")

    ct = encrypt_secret("sk-secret-1234", key="test-key-wire")
    assert decrypt_credential_secret({"secret_ciphertext": ct}, aead_key="test-key-wire") == "sk-secret-1234"
    with pytest.raises(OutboundCredentialError):
        decrypt_credential_secret({"secret_ciphertext": ""})

    assert build_auth_headers("anthropic", "sk-1") == {"x-api-key": "sk-1"}
    assert build_auth_headers("anthropic", "tok-1", cred_type="oauth") == {"Authorization": "Bearer tok-1"}
    assert build_upstream_url("https://api.openai.com/v1", "openai", "gpt-5") == "https://api.openai.com/v1/chat/completions"
    assert (
        build_upstream_url("https://generativelanguage.googleapis.com", "gemini_v1beta", "gemini-2.5-pro", ":streamGenerateContent?alt=sse")
        == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-pro:streamGenerateContent?alt=sse"
    )


def test_merge_upstream_headers_beta_union_and_mock_validation() -> None:
    merged = merge_upstream_headers(
        {"x-api-key": "sk-1", "anthropic-beta": "beta-a"},
        {"Anthropic-Beta": "beta-b, beta-a"},
        inbound_headers={"anthropic-beta": "beta-c", "x-mock-org": "org1"},
        passthrough_mock_headers=True,
    )
    assert merged["X-Mock-Org"] == "org1"
    assert merged["Anthropic-Beta"] == "beta-c,beta-a,beta-b"

    with pytest.raises(OutboundClientError):
        merge_upstream_headers(
            {},
            {},
            inbound_headers={"X-Mock-Org": "bad\norg"},
            passthrough_mock_headers=True,
        )


def test_m7_r2_bug2_and_imp2_anthropic_mock_ascii_and_extra_headers_strip() -> None:
    from app.atoms.L3_protocol_bridge.outbound_wire_headers import extract_provider_headers

    for bad_hdr in (
        {"anthropic-version": "2023-06-01\x00bad"},
        {"anthropic-version": "2023-06-01\r\nX-Inj: 1"},
        {"anthropic-version": "café"},
        {"anthropic-beta": "beta\x7f"},
        {"X-Mock-Org": "café"},
        {"X-Mock-Scenario": "s\u2603"},
    ):
        with pytest.raises(OutboundClientError) as exc_info:
            merge_upstream_headers({}, {}, inbound_headers=bad_hdr, passthrough_mock_headers=True)
        assert exc_info.value.http_status == 400
        assert exc_info.value.code == "invalid_header"

    prov = {
        "extra": {
            "extra_headers": {
                "Host": "evil.com",
                "Transfer-Encoding": "chunked",
                "Proxy-Authorization": "Basic abc",
                "x-auth-token": "secret",
                "anthropic-api-key": "secret",
                "openai-api-key": "secret",
                "X-Bad-Ctl": "val\r\n",
                "X-Bad-NonAscii": "café",
                "X-Good": "ok-1",
            }
        }
    }
    assert extract_provider_headers(prov) == {"X-Good": "ok-1"}


def test_merge_upstream_headers_ua_policy_hook_and_legacy_compat() -> None:
    # Legacy caller (provider=None, no UA kwargs) does NOT inject inbound User-Agent
    legacy = merge_upstream_headers(
        {"Authorization": "Bearer k"},
        {},
        inbound_headers={"User-Agent": "python-httpx/0.27", "anthropic-version": "2023-06-01"},
    )
    assert "User-Agent" not in legacy and "user-agent" not in legacy
    assert legacy["anthropic-version"] == "2023-06-01"

    prov = {
        "extra": {
            "ua_mode": "fallback",
            "user_agent": "HermesAgent/1.0",
            "extra_headers": {"X-Prov": "1", "User-Agent": "LegacyUA/0"},
        }
    }
    merged = merge_upstream_headers(
        {"Authorization": "Bearer real-k"},
        {"Anthropic-Beta": "b-tx"},
        inbound_headers={"User-Agent": "python-httpx/0.27", "Anthropic-Beta": "b-in"},
        provider=prov,
        hook_ua_mode="override",
        hook_user_agent="HookUA/2.0",
        hook_headers={"X-Hook": "h1", "Authorization": "Bearer rogue"},
    )
    assert merged["User-Agent"] == "HookUA/2.0"
    assert merged["X-Prov"] == "1"
    assert merged["X-Hook"] == "h1"
    assert merged["Authorization"] == "Bearer real-k"
    assert merged["Anthropic-Beta"] == "b-in,b-tx"
