"""Unit tests for L0_foundation/crypto_aead."""
from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app.atoms.L0_foundation.crypto_aead import (
    CryptoError,
    decrypt_secret,
    encrypt_secret,
    fingerprint_secret,
    generate_aead_key,
    get_aead_key_source,
    hash_token,
    mask_secret,
    redact_secrets,
)


def _clear_secret_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("NH_ROUTER_SECRET_KEY", "NH_MASTER_KEY", "ROUTER_MASTER_KEY"):
        monkeypatch.delenv(var, raising=False)


def test_encrypt_decrypt_roundtrip_with_fernet_key_and_passphrase() -> None:
    fernet_key = generate_aead_key()
    assert len(fernet_key) == 44

    token = encrypt_secret("sk-ant-real-secret-9999", key=fernet_key)
    assert token != "sk-ant-real-secret-9999"
    assert decrypt_secret(token, key=fernet_key) == "sk-ant-real-secret-9999"
    # Direct interoperability with cryptography.fernet.Fernet
    assert Fernet(fernet_key.encode("ascii")).decrypt(token.encode("ascii")).decode("utf-8") == "sk-ant-real-secret-9999"

    # Arbitrary passphrase and raw 32-byte key both normalize cleanly
    pass_token = encrypt_secret("my-oauth-refresh", key="my-arbitrary-passphrase")
    assert decrypt_secret(pass_token, key="my-arbitrary-passphrase") == "my-oauth-refresh"

    raw_32 = b"0123456789abcdef0123456789abcdef"
    raw_token = encrypt_secret("raw-key-secret", key=raw_32)
    assert decrypt_secret(raw_token, key=raw_32) == "raw-key-secret"


def test_env_key_precedence_and_dynamic_settings_override(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_secret_env(monkeypatch)
    key_primary = generate_aead_key()
    key_master = generate_aead_key()
    key_router = generate_aead_key()

    monkeypatch.setenv("ROUTER_MASTER_KEY", key_router)
    assert get_aead_key_source() == "env"
    ct_router = encrypt_secret("v1")
    assert decrypt_secret(ct_router, key=key_router) == "v1"

    monkeypatch.setenv("NH_MASTER_KEY", key_master)
    ct_master = encrypt_secret("v2")
    assert decrypt_secret(ct_master, key=key_master) == "v2"

    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key_primary)
    ct_primary = encrypt_secret("v3")
    assert decrypt_secret(ct_primary, key=key_primary) == "v3"


def test_ephemeral_key_fallback_when_env_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_secret_env(monkeypatch)
    assert get_aead_key_source() == "ephemeral"
    ct1 = encrypt_secret("ephemeral-value")
    ct2 = encrypt_secret("ephemeral-value")
    assert ct1 != ct2  # Fernet uses random IV
    assert decrypt_secret(ct1) == "ephemeral-value"
    assert decrypt_secret(ct2) == "ephemeral-value"


def test_decrypt_rejects_wrong_key_tampered_and_empty_ciphertext(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_secret_env(monkeypatch)
    k1 = generate_aead_key()
    k2 = generate_aead_key()
    ct = encrypt_secret("top-secret", key=k1)

    with pytest.raises(CryptoError):
        decrypt_secret(ct, key=k2)

    tampered = ct[:-2] + ("AA" if ct[-2:] != "AA" else "BB")
    with pytest.raises(CryptoError):
        decrypt_secret(tampered, key=k1)

    for bad_ct in ("", "not-a-valid-fernet-token"):
        with pytest.raises(CryptoError):
            decrypt_secret(bad_ct, key=k1)

    with pytest.raises(CryptoError):
        decrypt_secret(None, key=k1)  # type: ignore[arg-type]

    with pytest.raises(CryptoError):
        encrypt_secret("abc", key="")

    with pytest.raises(CryptoError):
        decrypt_secret(ct, key=b"")


def test_encrypt_handles_empty_and_unicode_and_rejects_non_str() -> None:
    key = generate_aead_key()
    ct_empty = encrypt_secret("", key=key)
    assert decrypt_secret(ct_empty, key=key) == ""

    secret_vi = "khóa-bí-mật-🔑"
    ct_vi = encrypt_secret(secret_vi, key=key)
    assert decrypt_secret(ct_vi, key=key) == secret_vi

    with pytest.raises(CryptoError):
        encrypt_secret(12345, key=key)  # type: ignore[arg-type]


def test_hash_token_and_fingerprint_secret() -> None:
    h1 = hash_token("sk-client-alpha-1234")
    h2 = hash_token("sk-client-alpha-1234")
    h3 = hash_token("sk-client-beta-1234")
    assert len(h1) == 64
    assert h1 == h2
    assert h1 != h3
    assert all(c in "0123456789abcdef" for c in h1)

    fp = fingerprint_secret("sk-client-alpha-1234")
    assert len(fp) == 16
    assert h1.startswith(fp)
    assert len(fingerprint_secret("sk-client-alpha-1234", length=8)) == 8

    with pytest.raises(ValueError):
        hash_token("")
    with pytest.raises(ValueError):
        fingerprint_secret("")
    with pytest.raises(ValueError):
        fingerprint_secret("abc", length=0)
    with pytest.raises(ValueError):
        fingerprint_secret("abc", length=65)


def test_mask_secret_prefixes_short_secrets_and_no_length_leak() -> None:
    bullets = "\u2022" * 8
    assert mask_secret("sk-ant-api03-secretvalue1234") == f"sk-{bullets}1234"
    assert mask_secret("sk-client-abcdef9f3a") == f"sk-client-{bullets}9f3a"
    assert mask_secret("nhc_cursor_token_1234") == f"nhc_{bullets}1234"
    assert mask_secret("AIzaSyDummyKeyValue1234") == f"{bullets}1234"

    for short in ("", "abc", "sk-1234", "12345678", "sk-client-12"):
        assert mask_secret(short) == bullets

    # Output length for same prefix does not vary with input secret length
    m_short = mask_secret("sk-shortkey-1234")
    m_long = mask_secret("sk-" + ("x" * 60) + "1234")
    assert m_short == m_long == f"sk-{bullets}1234"

    with pytest.raises(CryptoError):
        mask_secret(None)  # type: ignore[arg-type]


def test_redact_secrets_patterns_and_known_secrets() -> None:
    assert redact_secrets("") == ""
    raw = (
        "Error calling https://generativelanguage.googleapis.com/v1beta/models/gemini:generateContent?key=AIzaSyTestSecret987654&alt=sse "
        "with header x-api-key: raw-provider-key-999 and x-goog-api-key: AIzaSyOtherKey1111 "
        "and Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig "
        'and body {"api_key": "sk-proj-secret12345678", "access_token": "ya29.secret_oauth_token"} '
        "and sk-ant-api03-verysecretvalue and custom=my-custom-provider-secret "
        "while preserving sk-\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u20221234"
    )
    scrubbed = redact_secrets(raw, known_secrets=["my-custom-provider-secret", "raw-provider-key-999"])
    for leaked in (
        "AIzaSyTestSecret987654",
        "AIzaSyOtherKey1111",
        "raw-provider-key-999",
        "eyJhbGciOiJIUzI1NiJ9.payload.sig",
        "sk-proj-secret12345678",
        "ya29.secret_oauth_token",
        "sk-ant-api03-verysecretvalue",
        "my-custom-provider-secret",
    ):
        assert leaked not in scrubbed
    assert "[REDACTED]" in scrubbed
    assert "sk-\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u20221234" in scrubbed


def test_redact_secrets_interval_merging_no_tail_leak_and_no_marker_corruption() -> None:
    r_bearer = redact_secrets("Bearer eyJhbGci1234superSecretPayload.sig", known_secrets=["1234"])
    assert r_bearer == "Bearer [REDACTED]"

    r_sk = redact_secrets("Error calling sk-ant-api03-my1234realUpstreamSecretKey", known_secrets=["1234"])
    assert r_sk == "Error calling [REDACTED]"

    r_marker = redact_secrets("val=secret123", known_secrets=["secret123", "REDA"])
    assert r_marker == "val=[REDACTED]"


def test_redact_secrets_json_single_quoted_dicts_masked_preservation_and_query_boundaries() -> None:
    json_payload = (
        '{"x-api-key": "raw-json-xapi-999", "x-goog-api-key": "raw-goog-999", '
        '"x-auth-token": "raw-xauth-999", "anthropic-api-key": "raw-ant-999", '
        '"openai-api-key": "raw-oai-999", "authorization": "Bearer raw-auth-999", '
        '"proxy-authorization": "Basic cmF3LXByb3h5"}'
    )
    scrubbed_json = redact_secrets(json_payload)
    for leaked in ("raw-json-xapi-999", "raw-goog-999", "raw-xauth-999", "raw-ant-999", "raw-oai-999", "raw-auth-999", "cmF3LXByb3h5"):
        assert leaked not in scrubbed_json

    py_dict = (
        "{'Authorization': 'Bearer secret-dict-auth-123', 'X-Api-Key': 'secret-dict-xapi-999', "
        "'apiKey': 'secret-dict-apikey', 'password': 'secret-dict-password'}"
    )
    scrubbed_dict = redact_secrets(py_dict)
    assert scrubbed_dict == (
        "{'Authorization': 'Bearer [REDACTED]', 'X-Api-Key': '[REDACTED]', "
        "'apiKey': '[REDACTED]', 'password': '[REDACTED]'}"
    )

    # Preserve already-masked secrets containing bullets (\u2022) everywhere
    b = "\u2022" * 8
    for masked in (
        f"Authorization: Bearer sk-client-{b}9f3a",
        f'{{"api_key": "sk-{b}1234"}}',
        f"{{'X-Api-Key': 'sk-{b}1234'}}",
        f"https://example.com/v1?key=sk-{b}1234",
        f"Authorization: Bearer sk-ant-api03-abcdefgh-{b}1234",
    ):
        assert redact_secrets(masked) == masked

    # Stop at '&' in query strings without truncating non-secret params or deleting param names
    assert redact_secrets("https://example.com/v1?api_key=abc&alt=sse") == "https://example.com/v1?api_key=[REDACTED]&alt=sse"
    assert (
        redact_secrets("https://example.com/v1?api_key=abc&key=def&token=ghi")
        == "https://example.com/v1?api_key=[REDACTED]&key=[REDACTED]&token=[REDACTED]"
    )


def test_redact_secrets_oauth_query_params_and_fragment_preservation() -> None:
    assert (
        redact_secrets("https://example.com/v1?refresh_token=mysecret123&client_secret=cs123&secret_key=sk123&alt=sse")
        == "https://example.com/v1?refresh_token=[REDACTED]&client_secret=[REDACTED]&secret_key=[REDACTED]&alt=sse"
    )
    assert (
        redact_secrets("https://example.com/v1?api-key=ak123&x-api-key=xak456&alt=sse")
        == "https://example.com/v1?api-key=[REDACTED]&x-api-key=[REDACTED]&alt=sse"
    )
    assert redact_secrets("https://example.com/v1?api_key=abc#frag") == "https://example.com/v1?api_key=[REDACTED]#frag"
    assert redact_secrets("https://example.com/v1?x-api-key=abc#frag") == "https://example.com/v1?x-api-key=[REDACTED]#frag"
    assert (
        redact_secrets("https://example.com/v1?refresh_token=rt123&alt=sse#frag")
        == "https://example.com/v1?refresh_token=[REDACTED]&alt=sse#frag"
    )
    assert redact_secrets("x-api-key: raw-key-123#note") == "x-api-key: [REDACTED]#note"


def test_redact_secrets_extended_schemes_and_quoted_header_values() -> None:
    assert redact_secrets("Authorization: Token tok_custom_998877") == "Authorization: Token [REDACTED]"
    assert redact_secrets("Authorization: ApiKey ak_secret_112233") == "Authorization: ApiKey [REDACTED]"
    assert redact_secrets("Authorization: Api-Key ak_dash_445566") == "Authorization: Api-Key [REDACTED]"
    assert redact_secrets("Authorization: Api_Key ak_under_778899") == "Authorization: Api_Key [REDACTED]"
    assert redact_secrets("Authorization: Digest dig_secret_123456") == "Authorization: Digest [REDACTED]"
    assert redact_secrets("Authorization: OAuth oa_secret_654321") == "Authorization: OAuth [REDACTED]"
    assert redact_secrets('x-api-key: "hdr_quoted_554433"') == 'x-api-key: "[REDACTED]"'
    assert redact_secrets('x-api-key: \\"hdr_esc_554433\\"') == 'x-api-key: \\"[REDACTED]\\"'
    assert redact_secrets("x-api-key: 'hdr_single_667788'") == "x-api-key: '[REDACTED]'"
    assert redact_secrets('Authorization: Token "quoted_tok_1122"') == 'Authorization: Token "[REDACTED]"'
    assert redact_secrets("{'Authorization': 'Token dict_tok_999'}") == "{'Authorization': 'Token [REDACTED]'}"
    assert redact_secrets("Token count exceeded limit") == "Token count exceeded limit"


def test_redact_secrets_oauth_prose_preserved_while_header_redacted() -> None:
    assert redact_secrets("OAuth authorization code flow") == "OAuth authorization code flow"
    assert redact_secrets("Authorization: OAuth sec_oauth_123") == "Authorization: OAuth [REDACTED]"
    assert redact_secrets('{"authorization": "OAuth sec_oauth_123"}') == '{"authorization": "OAuth [REDACTED]"}'


def test_m7_r2_bug1_prose_after_auth_schemes_not_corrupted() -> None:
    assert redact_secrets("Basic authentication failed") == "Basic authentication failed"
    assert redact_secrets("ApiKey missing in request") == "ApiKey missing in request"
    assert redact_secrets("Bearer tokens expired") == "Bearer tokens expired"
    assert redact_secrets("Token validation failed") == "Token validation failed"
    assert redact_secrets("Bearer eyJhbGciOiJIUzI1NiJ9.abc") == "Bearer [REDACTED]"
    assert redact_secrets("Basic dXNlcjpwYXNz") == "Basic [REDACTED]"
    assert redact_secrets("ApiKey sk_live_123456") == "ApiKey [REDACTED]"
    assert redact_secrets("Token tok_live_123456") == "Token [REDACTED]"
    assert redact_secrets("Authorization: Basic secretword") == "Authorization: Basic [REDACTED]"


def test_v040_redacts_query_apikey_auth_short_bearer_and_extended_dict_keys() -> None:
    assert (
        redact_secrets("https://generativelanguage.googleapis.com/v1beta/models?apikey=AIza99&auth=tok99&alt=sse")
        == "https://generativelanguage.googleapis.com/v1beta/models?apikey=[REDACTED]&auth=[REDACTED]&alt=sse"
    )
    assert redact_secrets("Bearer mysecretkey") == "Bearer [REDACTED]"
    payload = (
        '{"token_value": "tv_123", "api_secret": "as_456", '
        '"private_key": "pk_789", "credential": "cred_000"}'
    )
    scrubbed = redact_secrets(payload)
    for raw in ("tv_123", "as_456", "pk_789", "cred_000"):
        assert raw not in scrubbed
    assert scrubbed.count("[REDACTED]") == 4


def test_redact_secrets_escaped_quotes_in_header_values() -> None:
    assert redact_secrets('x-api-key="sec\\"ret123"') == 'x-api-key="[REDACTED]"'
    assert "ret123" not in redact_secrets('x-api-key="sec\\"ret123"')
    assert redact_secrets("x-api-key='sec\\'ret456'") == "x-api-key='[REDACTED]'"
    assert redact_secrets('x-api-key="sec\\"ret123", note="public"') == 'x-api-key="[REDACTED]", note="public"'
    assert redact_secrets(r'x-api-key=\"secret123\", note=\"ok\"') == r'x-api-key=\"[REDACTED]\", note=\"ok\"'
    assert redact_secrets('Authorization: Bearer "tok\\"abc123"') == 'Authorization: Bearer "[REDACTED]"'


