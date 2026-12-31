"""Unit tests for L3_protocol_bridge/outbound_translator (Atom #25)."""
from __future__ import annotations

import httpx
import pytest
from starlette.datastructures import Headers
from protocol_bridge import (
    InMemoryLRUSidecar,
    build_recovery_request,
    resolve_capabilities,
    translate_response,
)

from app.atoms.L0_foundation.crypto_aead import encrypt_secret
from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotCredential, SnapshotLeg, SnapshotProvider
from app.atoms.L3_protocol_bridge.outbound_translator import (
    OutboundClientError,
    OutboundCredentialError,
    OutboundLegPolicyError,
    OutboundTranslation,
    build_auth_headers,
    build_issuer_id,
    build_upstream_url,
    decrypt_credential_secret,
    merge_upstream_headers,
    rebuild_translation_wire,
    translate_for_attempt,
)


@pytest.mark.parametrize("base", ["https://chatgpt.com/backend-api/codex", "https://chatgpt.com/backend-api/codex/", "https://chatgpt.com/backend-api/codex/responses"])
def test_aud02_codex_initial_and_recovery_url(base: str) -> None:
    out = translate_for_attempt(original_payload={"messages": [{"role": "user", "content": "hi"}]},
        src_proto="openai", up_proto="openai_responses", leg=_leg(), provider=_prov(base_url=base),
        cred=_cred(cred_type="oauth"), session_id="s", sidecar=None, aead_key="test-master-key")
    assert out.url == "https://chatgpt.com/backend-api/codex/responses"
    recovery_url, headers = rebuild_translation_wire(out.tx, base_url=base, target_model=out.target_model, base_headers=out.base_headers)
    assert recovery_url == out.url
    assert headers.get("originator") == "codex_cli_rs"
    assert build_upstream_url("https://api.openai.com", "openai_responses", "m") == "https://api.openai.com/v1/responses"


@pytest.mark.parametrize("configured,client,hook,expected", [
    ("Provider/1", "Client/1", {"hook_headers": {"user-agent": "Hook/1"}}, "Hook/1"),
    ("Provider/1", "Client/1", {"hook_headers": {"UsEr-AgEnT": "Hook/2"}}, "Hook/2"),
    ("Provider/1", "Client/1", {"hook_ua_mode": "override", "hook_user_agent": "Hook/3"}, "Hook/3"),
    ("Provider/1", "Client/1", {}, "Provider/1"),
    ("", "Client/1", {}, "Client/1"),
    ("", "", {}, "codex_cli_rs/0.167.1"),
])
def test_codex_ua_initial_and_recovery(configured: str, client: str, hook: dict, expected: str) -> None:
    base = "https://chatgpt.com/backend-api/codex"
    out = translate_for_attempt(
        original_payload={"messages": [{"role": "user", "content": "hi"}]},
        src_proto="openai", up_proto="openai_responses", leg=_leg(),
        provider=_prov(base_url=base, extra={"ua_mode": "override", "user_agent": configured}),
        cred=_cred(cred_type="oauth"), session_id="s", sidecar=None, aead_key="test-master-key",
        inbound_headers={"User-Agent": client} if client else {}, **hook,
    )
    _, retry = rebuild_translation_wire(out.tx, base_url=base, target_model=out.target_model, base_headers=out.base_headers)
    for headers in (out.headers, out.base_headers, retry):
        request = httpx.Request("POST", out.url, headers=headers)
        assert request.headers.get_list("user-agent") == [expected]
        assert request.headers["originator"] == "codex_cli_rs"


@pytest.mark.parametrize("expires_at,expected_calls,expected_token", [(1.0, 1, "fresh-access"), (9999999999.0, 0, "still-fresh")])
def test_aud_snapshot_only_codex_refresh_uses_custom_key_without_db(
    expires_at: float, expected_calls: int, expected_token: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import importlib
    from app.atoms.L0_foundation.crypto_aead import encrypt_secret, redact_secrets

    key = "snapshot-only-custom-key"
    calls: list[httpx.Request] = []
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"access_token": "fresh-access", "refresh_token": "rotated-refresh", "expires_in": 3600})
    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setenv("NH_ROUTER_DB", "Z:\\must-not-be-opened\\router.db")
    translator_module = importlib.import_module("app.atoms.L3_protocol_bridge.outbound_translator.atom")
    def db_forbidden(*_args: object, **_kwargs: object) -> tuple[str, str]:
        raise AssertionError("snapshot-only refresh must not consult the environment DB")
    monkeypatch.setattr(translator_module, "load_and_refresh_codex_cred", db_forbidden)
    credential = _cred(
        "still-fresh", key=key, cred_type="oauth", cred_id="snapshot-codex",
        secret_ciphertext=encrypt_secret("still-fresh", key=key),
        oauth_refresh_ciphertext=encrypt_secret("refresh-secret", key=key),
        oauth_expires_at=expires_at,
        oauth_meta={"provider": "chatgpt_codex", "account_id": "acct-stable"},
    )
    out = translate_for_attempt(
        original_payload={"messages": [{"role": "user", "content": "hi"}]},
        src_proto="openai", up_proto="openai_responses", leg=_leg(),
        provider=_prov(base_url="https://chatgpt.com/backend-api/codex", auth_mode="oauth"),
        cred=credential, session_id="snapshot-session", sidecar=None, aead_key=key,
        http_client=client,
    )
    token = out.headers["Authorization"].removeprefix("Bearer ")
    assert token == expected_token
    assert len(calls) == expected_calls
    assert out.issuer_id == "leg_1:snapshot-codex"
    assert out.headers["ChatGPT-Account-ID"] == "acct-stable"
    assert "refresh-secret" not in repr(out)
    assert redact_secrets(f"rejected {token}", known_secrets=[token]) == "rejected [REDACTED]"


def _prov(**overrides: object) -> SnapshotProvider:
    base: dict[str, object] = {
        "id": "prov_1",
        "name": "Prov 1",
        "prefix": "p1",
        "base_url": "https://api.example.com/v1",
        "protocol": "openai",
        "auth_mode": "api_key",
        "billing_mode": "topup",
        "status": "active",
        "balance_api_path": "",
        "poll_interval_sec": 300,
        "last_balance_vnd": 0.0,
        "quota_unit": "",
        "quota_limit": 0.0,
        "reset_day": 1,
        "quota_exhausted_until": 0.0,
        "protocol_capabilities": {},
        "extra": {},
    }
    base.update(overrides)
    return SnapshotProvider(**base)  # type: ignore[arg-type]


def _leg(**overrides: object) -> SnapshotLeg:
    base: dict[str, object] = {
        "id": "leg_1",
        "provider_id": "prov_1",
        "name": "Leg 1",
        "model_id": "gpt-5",
        "enabled": True,
        "entity_revision": 1,
        "key_generation": 1,
        "max_context": 128000,
        "allow_context_up_to": 128000,
        "max_output": 8192,
        "allow_output_up_to": 8192,
        "capabilities": {},
        "catalog_capabilities": {},
        "protocol_capabilities": {},
        "time_windows": (),
        "error_script_preset": "standard",
        "error_script": {},
        "pricing": {},
        "credentials": (),
    }
    base.update(overrides)
    return SnapshotLeg(**base)  # type: ignore[arg-type]


def _cred(secret_plain: str = "sk-upstream-secret-1234", *, key: str = "test-master-key", **overrides: object) -> SnapshotCredential:
    base: dict[str, object] = {
        "cred_id": "cred_a",
        "leg_id": "leg_1",
        "cred_type": "api_key",
        "label": "Primary",
        "secret_ciphertext": encrypt_secret(secret_plain, key=key),
        "masked_value": "sk-••••••••1234",
        "key_fingerprint": "fp_1",
        "key_generation": 1,
        "oauth_email": "",
        "oauth_refresh_ciphertext": "",
        "oauth_expires_at": 0.0,
        "status": "active",
        "cooldown_until": 0.0,
        "sort_order": 0,
    }
    base.update(overrides)
    return SnapshotCredential(**base)  # type: ignore[arg-type]


def test_rc02_issuer_id_flat_and_oauth_refresh_continuity() -> None:
    assert build_issuer_id("leg-1", "cred-a") == "leg-1:cred-a"
    with pytest.raises(ValueError):
        build_issuer_id("", "cred-a")
    with pytest.raises(ValueError):
        build_issuer_id("leg-1", "  ")

    sidecar = InMemoryLRUSidecar()
    resp_body = {
        "id": "resp_1",
        "model": "gpt-5",
        "status": "completed",
        "output": [
            {"id": "rs_abc", "type": "reasoning", "encrypted_content": "enc_reasoning_xyz", "summary": [{"type": "summary_text", "text": "thought"}]},
            {"id": "fc_item_1", "type": "function_call", "call_id": "call_1", "name": "lookup", "arguments": "{}"},
        ],
    }
    translate_response(
        resp_body,
        "openai_responses",
        "openai",
        model_id="gpt-5",
        issuer_id="leg-1:cred-a",
        session_id="sess_rc02",
        sidecar=sidecar,
    )

    follow_payload = {
        "model": "gpt-5",
        "messages": [
            {"role": "user", "content": "Run lookup"},
            {"role": "assistant", "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "lookup", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "call_1", "content": '{"ok":true}'},
        ],
    }
    prov = _prov(protocol="openai_responses", auth_mode="oauth", base_url="https://api.example.com/v1")
    leg = _leg(id="leg-1", model_id="gpt-5")

    # OAuth access token rotates (ciphertext changes), cred_id stays cred-a -> continuity preserved!
    cred_refreshed = _cred("ya29.refreshed-token", cred_id="cred-a", leg_id="leg-1", cred_type="oauth")
    out_same = translate_for_attempt(
        original_payload=follow_payload,
        src_proto="openai",
        up_proto="openai_responses",
        leg=leg,
        provider=prov,
        cred=cred_refreshed,
        session_id="sess_rc02",
        sidecar=sidecar,
        aead_key="test-master-key",
    )
    assert isinstance(out_same, OutboundTranslation)
    assert out_same.issuer_id == "leg-1:cred-a"
    assert "ya29.refreshed-token" not in out_same.issuer_id
    assert "ya29.refreshed-token" not in repr(out_same)
    inp_items = out_same.tx.payload["input"]
    assert any(it.get("type") == "reasoning" and it.get("encrypted_content") == "enc_reasoning_xyz" for it in inp_items)
    assert any(it.get("type") == "function_call" and it.get("id") == "fc_item_1" for it in inp_items)

    # Switching to cred-b -> foreign sidecar stripped
    cred_other = _cred("ya29.other-account", cred_id="cred-b", leg_id="leg-1", cred_type="oauth")
    out_other = translate_for_attempt(
        original_payload=follow_payload,
        src_proto="openai",
        up_proto="openai_responses",
        leg=leg,
        provider=prov,
        cred=cred_other,
        session_id="sess_rc02",
        sidecar=sidecar,
        aead_key="test-master-key",
    )
    inp_other = out_other.tx.payload["input"]
    assert not any(it.get("type") == "reasoning" for it in inp_other)
    assert all("id" not in it for it in inp_other if it.get("type") == "function_call")


def test_rc04_exception_classification_and_original_payload_immutability() -> None:
    sidecar = InMemoryLRUSidecar()
    prov = _prov(protocol="openai")
    leg = _leg(model_id="gpt-4o")
    cred = _cred()

    with pytest.raises(OutboundClientError) as exc_stateless:
        translate_for_attempt(
            original_payload={"model": "gpt-5", "previous_response_id": "resp_1", "input": "hi"},
            src_proto="openai_responses",
            up_proto="openai",
            leg=leg,
            provider=prov,
            cred=cred,
            session_id="s1",
            sidecar=sidecar,
            aead_key="test-master-key",
        )
    assert exc_stateless.value.http_status == 400
    assert exc_stateless.value.to_error_dict()["error"]["code"] == "stateless_previous_response_id_forbidden"

    with pytest.raises(OutboundClientError) as exc_bad_payload:
        translate_for_attempt(
            original_payload={"model": "gpt-4o"},
            src_proto="openai",
            up_proto="anthropic",
            leg=leg,
            provider=prov,
            cred=cred,
            session_id="s1",
            sidecar=sidecar,
            aead_key="test-master-key",
        )
    assert exc_bad_payload.value.http_status == 400

    caps_reject = resolve_capabilities({"native_tools_policy": "reject_400"}, dst_proto="anthropic")
    payload_with_tools = {
        "model": "gpt-5",
        "input": [{"role": "user", "content": "hi"}],
        "tools": [{"type": "mcp", "server_label": "z"}, {"type": "function", "name": "alpha", "parameters": {}}],
    }
    with pytest.raises(OutboundLegPolicyError) as exc_policy:
        translate_for_attempt(
            original_payload=payload_with_tools,
            src_proto="openai_responses",
            up_proto="anthropic",
            leg=leg,
            provider=_prov(protocol="anthropic"),
            cred=cred,
            session_id="s1",
            sidecar=sidecar,
            capabilities=caps_reject,
            aead_key="test-master-key",
        )
    assert exc_policy.value.http_status == 400
    assert [t.get("type") for t in payload_with_tools["tools"]] == ["mcp", "function"]


def test_rc07_build_upstream_url_matrix_and_edge_cases() -> None:
    assert build_upstream_url("http://127.0.0.1:8787", "openai", "gpt-4o") == "http://127.0.0.1:8787/v1/chat/completions"
    assert build_upstream_url("http://127.0.0.1:8787/org/org-a", "anthropic", "claude") == "http://127.0.0.1:8787/org/org-a/v1/messages"
    assert build_upstream_url("https://api.example.com/v1/", "openai_responses", "gpt-5") == "https://api.example.com/v1/responses"
    assert build_upstream_url("https://api.example.com/v1/chat/completions", "openai", "gpt-4o") == "https://api.example.com/v1/chat/completions"

    assert build_upstream_url("http://127.0.0.1:8787", "gemini_v1beta", "gemini-2.5-pro") == "http://127.0.0.1:8787/v1beta/models/gemini-2.5-pro:generateContent"
    assert build_upstream_url("https://generativelanguage.googleapis.com/v1beta", "gemini_v1beta", "gemini-2.5-pro", ":streamGenerateContent?alt=sse") == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-pro:streamGenerateContent?alt=sse"
    assert build_upstream_url("https://generativelanguage.googleapis.com/v1beta/models", "gemini_v1beta", "gemini-2.5-flash") == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    assert build_upstream_url("https://example.com/v1beta/models/gemini-2.5-pro:generateContent", "gemini_v1beta", "gemini-2.5-pro", ":streamGenerateContent?alt=sse") == "https://example.com/v1beta/models/gemini-2.5-pro:streamGenerateContent?alt=sse"

    with pytest.raises(ValueError):
        build_upstream_url("", "openai", "gpt-4o")
    with pytest.raises(ValueError):
        build_upstream_url("https://api.example.com", "bedrock", "m1")


def test_route_stream_flag_gemini_zero_copy_and_rc08() -> None:
    sidecar = InMemoryLRUSidecar()
    cred = _cred()

    out_gem = translate_for_attempt(
        original_payload={"contents": [{"role": "user", "parts": [{"text": "hi"}]}]},
        src_proto="gemini_v1beta",
        up_proto="gemini_v1beta",
        leg=_leg(model_id="gemini-2.5-pro"),
        provider=_prov(protocol="gemini", base_url="http://127.0.0.1:8787"),
        cred=cred,
        session_id="s1",
        sidecar=sidecar,
        route_stream_flag=None,
        aead_key="test-master-key",
    )
    assert out_gem.tx.zero_copy is True
    assert "stream" not in out_gem.tx.payload
    assert out_gem.upstream_stream is False
    assert out_gem.url.endswith(":generateContent")

    out_gem_oai = translate_for_attempt(
        original_payload={"contents": [{"role": "user", "parts": [{"text": "hi"}]}]},
        src_proto="gemini_v1beta",
        up_proto="openai",
        leg=_leg(model_id="gpt-4o"),
        provider=_prov(protocol="openai"),
        cred=cred,
        session_id="s1",
        sidecar=sidecar,
        route_stream_flag=True,
        aead_key="test-master-key",
    )
    assert out_gem_oai.tx.payload["stream"] is True
    assert out_gem_oai.tx.payload["stream_options"] == {"include_usage": True}
    assert out_gem_oai.upstream_stream is True

    caps_req_stream = resolve_capabilities({"require_stream_for_responses": True}, dst_proto="openai_responses")
    out_rc08 = translate_for_attempt(
        original_payload={"model": "gpt-5", "stream": False, "messages": [{"role": "user", "content": "hi"}]},
        src_proto="openai",
        up_proto="openai_responses",
        leg=_leg(model_id="gpt-5"),
        provider=_prov(protocol="openai_responses"),
        cred=cred,
        session_id="s1",
        sidecar=sidecar,
        capabilities=caps_req_stream,
        route_stream_flag=None,
        aead_key="test-master-key",
    )
    assert out_rc08.tx.upstream_stream_required is True
    assert out_rc08.upstream_stream is True


def test_rc07_merge_upstream_headers_case_insensitive_and_beta_union() -> None:
    merged = merge_upstream_headers(
        {"x-api-key": "sk-up"},
        {
            "anthropic-version": "2026-10-21",
            "anthropic-beta": "thinking-display-updates-2026-08-18,mid-conversation-output-config-2026-07-01",
        },
        inbound_headers={
            "Anthropic-Version": "2023-06-01",
            "Anthropic-Beta": "custom-1, thinking-display-updates-2026-08-18 ",
            "Authorization": "Bearer client-secret",
            "x-api-key": "client-key",
            "x-goog-api-key": "client-goog",
            "Host": "localhost",
            "Content-Length": "999",
            "X-Admin-Token": "adm",
        },
        passthrough_mock_headers=False,
        include_anthropic_inbound=True,
    )
    assert "Anthropic-Version" not in merged
    assert merged["anthropic-version"] == "2026-10-21"
    beta_key = next(k for k in merged if k.lower() == "anthropic-beta")
    assert merged[beta_key] == "custom-1,thinking-display-updates-2026-08-18,mid-conversation-output-config-2026-07-01"
    assert "Authorization" not in merged
    assert merged["x-api-key"] == "sk-up"
    assert "x-goog-api-key" not in merged
    assert "Host" not in merged
    assert "Content-Length" not in merged
    assert "X-Admin-Token" not in merged

    # Cross-protocol anthropic -> openai must NOT leak inbound anthropic headers
    merged_oai = merge_upstream_headers(
        {"Authorization": "Bearer up-key"},
        {},
        inbound_headers={"Anthropic-Version": "2023-06-01", "anthropic-beta": "custom-1"},
        passthrough_mock_headers=False,
        include_anthropic_inbound=False,
    )
    assert "anthropic-version" not in {k.lower() for k in merged_oai}
    assert "anthropic-beta" not in {k.lower() for k in merged_oai}


def test_passthrough_mock_headers_setting_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    inbound = {"x-mock-org": "org-a", "x-mock-scenario": "chaos-42"}
    monkeypatch.setenv("NH_PASSTHROUGH_MOCK_HEADERS", "0")
    h_off = merge_upstream_headers({}, {}, inbound_headers=inbound)
    assert "X-Mock-Org" not in h_off and "X-Mock-Scenario" not in h_off

    monkeypatch.setenv("NH_PASSTHROUGH_MOCK_HEADERS", "1")
    h_on = merge_upstream_headers({}, {}, inbound_headers=inbound)
    assert h_on["X-Mock-Org"] == "org-a"
    assert h_on["X-Mock-Scenario"] == "chaos-42"


def test_auth_headers_and_snapshot_aead_decryption() -> None:
    assert build_auth_headers("openai", "s1") == {"Authorization": "Bearer s1"}
    assert build_auth_headers("openai_responses", "s1") == {"Authorization": "Bearer s1"}
    assert build_auth_headers("anthropic", "s1", cred_type="api_key") == {"x-api-key": "s1"}
    assert build_auth_headers("anthropic", "s1", cred_type="oauth") == {"Authorization": "Bearer s1"}
    assert build_auth_headers("gemini_v1beta", "s1", cred_type="api_key") == {"x-goog-api-key": "s1"}
    assert build_auth_headers("gemini_v1beta", "s1", cred_type="oauth") == {"Authorization": "Bearer s1"}

    cred = _cred("sk-real-key")
    assert decrypt_credential_secret(cred, aead_key="test-master-key") == "sk-real-key"

    with pytest.raises(OutboundCredentialError):
        decrypt_credential_secret({"secret_ciphertext": "corrupted"}, aead_key="test-master-key")
    with pytest.raises(OutboundCredentialError):
        decrypt_credential_secret({"secret_ciphertext": ""}, aead_key="test-master-key")

    prov = _prov(protocol="openai", extra={"extra_headers": {"X-Custom-Prov": "v1", "Authorization": "should-not-win"}})
    out = translate_for_attempt(
        original_payload={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
        src_proto="openai",
        up_proto="openai",
        leg=_leg(model_id="gpt-4o"),
        provider=prov,
        cred=cred,
        session_id="s1",
        sidecar=InMemoryLRUSidecar(),
        aead_key="test-master-key",
    )
    assert out.headers["X-Custom-Prov"] == "v1"
    assert out.headers["Authorization"] == "Bearer sk-real-key"


def test_rebuild_translation_wire_for_rc11() -> None:
    sidecar = InMemoryLRUSidecar()
    cred = _cred("sk-ant-123")
    prov = _prov(protocol="anthropic", base_url="http://127.0.0.1:8787")
    leg = _leg(id="leg_ant", model_id="claude-sonnet-4-5")
    payload = {
        "model": "claude-sonnet-4-5",
        "messages": [
            {"role": "user", "content": "Think carefully"},
            {"role": "assistant", "content": [{"type": "thinking", "thinking": "step 1", "signature": "sig_bad"}, {"type": "text", "text": "ok"}]},
            {"role": "user", "content": "Continue"},
        ],
    }
    caps = resolve_capabilities({"thinking_api_style": "anthropic_adaptive"}, dst_proto="anthropic")
    out = translate_for_attempt(
        original_payload=payload,
        src_proto="anthropic",
        up_proto="anthropic",
        leg=leg,
        provider=prov,
        cred=cred,
        session_id="s_rc11",
        sidecar=sidecar,
        capabilities=caps,
        inbound_headers={"anthropic-beta": "custom-beta-1"},
        aead_key="test-master-key",
    )
    err_body = {"type": "error", "error": {"type": "invalid_request_error", "message": "Invalid signature in thinking block"}}
    rec = build_recovery_request(out.tx, 400, err_body, session_id="s_rc11", sidecar=sidecar, capabilities=caps)
    assert rec is not None
    url, hdrs = rebuild_translation_wire(
        rec,
        base_url="http://127.0.0.1:8787",
        target_model="claude-sonnet-4-5",
        base_headers=out.base_headers,
        inbound_headers={"anthropic-beta": "custom-beta-1"},
    )
    assert url == "http://127.0.0.1:8787/v1/messages"
    assert hdrs["x-api-key"] == "sk-ant-123"
    beta_val = hdrs[next(k for k in hdrs if k.lower() == "anthropic-beta")]
    assert "custom-beta-1" in beta_val


def test_rc07_url_query_params_starlette_headers_and_auth_hygiene() -> None:
    # Query parameters preserved & merged cleanly for static and Gemini URLs
    assert build_upstream_url("https://api.example.com/v1?api-version=2024-06-01", "openai", "gpt-4o") == "https://api.example.com/v1/chat/completions?api-version=2024-06-01"
    assert build_upstream_url("https://api.example.com/org/a/?tenant=42", "anthropic", "claude") == "https://api.example.com/org/a/v1/messages?tenant=42"
    assert (
        build_upstream_url("https://generativelanguage.googleapis.com/v1beta?key=abc", "gemini_v1beta", "gemini-2.5-pro", ":streamGenerateContent?alt=sse")
        == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-pro:streamGenerateContent?key=abc&alt=sse"
    )
    assert (
        build_upstream_url(
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-pro:generateContent?key=abc",
            "gemini_v1beta",
            "gemini-2.5-pro",
            ":streamGenerateContent?alt=sse",
        )
        == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-pro:streamGenerateContent?key=abc&alt=sse"
    )
    assert (
        build_upstream_url("https://generativelanguage.googleapis.com/v1beta", "gemini_v1beta", "models/gemini-2.5-pro")
        == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-pro:generateContent"
    )
    assert (
        build_upstream_url("https://gw.example.com/models/proxy/v1beta?tenant=42", "gemini_v1beta", "gemini-2.5-pro")
        == "https://gw.example.com/models/proxy/v1beta/models/gemini-2.5-pro:generateContent?tenant=42"
    )

    # Repeated Starlette Headers union cleanly
    st = Headers(raw=[(b"Anthropic-Beta", b"a, b"), (b"anthropic-beta", b"b, c"), (b"Anthropic-Version", b"2023-06-01"), (b"anthropic-version", b"2024-01-01")])
    merged = merge_upstream_headers({}, {}, inbound_headers=st, passthrough_mock_headers=False, include_anthropic_inbound=True)
    assert merged["anthropic-beta"] == "a,b,c"
    assert merged["anthropic-version"] == "2024-01-01"

    # Whitespace secret rejected
    with pytest.raises(OutboundCredentialError):
        build_auth_headers("openai", "   ")

    # Provider extra_headers + headers unioned, and stale competing auth headers stripped
    prov = _prov(
        protocol="anthropic",
        auth_mode="api_key",
        extra={
            "extra_headers": {"anthropic-beta": "beta-1", "Authorization": "Bearer stale", "x-api-key": "stale-1"},
            "headers": {"anthropic-beta": "beta-2", "x-goog-api-key": "stale-g"},
        },
    )
    out = translate_for_attempt(
        original_payload={"model": "claude-sonnet-4-5", "messages": [{"role": "user", "content": "hi"}]},
        src_proto="anthropic",
        up_proto="anthropic",
        leg=_leg(model_id="claude-sonnet-4-5"),
        provider=prov,
        cred=_cred("sk-real-ant"),
        session_id="s_hdr",
        sidecar=InMemoryLRUSidecar(),
        aead_key="test-master-key",
    )
    assert out.headers["x-api-key"] == "sk-real-ant"
    assert "Authorization" not in out.headers and "x-goog-api-key" not in out.headers
    assert out.headers["anthropic-beta"] == "beta-1,beta-2"


def test_provider_issuer_scope_and_mock_org_isolation() -> None:
    sidecar = InMemoryLRUSidecar()
    prov_shared = _prov(id="prov-resp", protocol="openai_responses", extra={"issuer_scope": "provider"})
    leg_frontier = _leg(id="leg-frontier", provider_id="prov-resp", model_id="mock-resp-frontier")
    leg_nonstream = _leg(id="leg-nonstream", provider_id="prov-resp", model_id="mock-resp-nonstream")
    cred_a = _cred("sk-a", cred_id="cred-a", leg_id="leg-frontier")
    cred_b = _cred("sk-b", cred_id="cred-b", leg_id="leg-nonstream")

    # Provider scope + X-Mock-Org=org-a -> same issuer_id across two different legs!
    out1 = translate_for_attempt(
        original_payload={"model": "mock-resp-frontier", "store": False, "input": [{"role": "user", "content": "hi"}]},
        src_proto="openai_responses",
        up_proto="openai_responses",
        leg=leg_frontier,
        provider=prov_shared,
        cred=cred_a,
        session_id="s-org",
        sidecar=sidecar,
        inbound_headers={"X-Mock-Org": "org-a"},
        passthrough_mock_headers=True,
        aead_key="test-master-key",
    )
    out2 = translate_for_attempt(
        original_payload={"model": "mock-resp-nonstream", "messages": [{"role": "user", "content": "hi"}]},
        src_proto="openai",
        up_proto="openai_responses",
        leg=leg_nonstream,
        provider=prov_shared,
        cred=cred_b,
        session_id="s-org",
        sidecar=sidecar,
        inbound_headers={"x-mock-org": "org-a"},
        passthrough_mock_headers=True,
        aead_key="test-master-key",
    )
    assert out1.issuer_id == "prov-resp:shared@org-a"
    assert out2.issuer_id == "prov-resp:shared@org-a"

    # Different X-Mock-Org=org-b -> isolated issuer_id, and passthrough=False omits @org
    out_org_b = translate_for_attempt(
        original_payload={"model": "mock-resp-nonstream", "messages": [{"role": "user", "content": "hi"}]},
        src_proto="openai",
        up_proto="openai_responses",
        leg=leg_nonstream,
        provider=prov_shared,
        cred=cred_b,
        session_id="s-org",
        sidecar=sidecar,
        inbound_headers={"X-Mock-Org": "org-b"},
        passthrough_mock_headers=True,
        aead_key="test-master-key",
    )
    assert out_org_b.issuer_id == "prov-resp:shared@org-b"

    out_no_pass = translate_for_attempt(
        original_payload={"model": "mock-resp-nonstream", "messages": [{"role": "user", "content": "hi"}]},
        src_proto="openai",
        up_proto="openai_responses",
        leg=leg_nonstream,
        provider=prov_shared,
        cred=cred_b,
        session_id="s-org",
        sidecar=sidecar,
        inbound_headers={"X-Mock-Org": "org-b"},
        passthrough_mock_headers=False,
        aead_key="test-master-key",
    )
    assert out_no_pass.issuer_id == "prov-resp:shared"


def test_mock_headers_duplicate_conflict_and_identical_normalization(monkeypatch: pytest.MonkeyPatch) -> None:
    sidecar = InMemoryLRUSidecar()
    prov = _prov(id="prov-resp", protocol="openai_responses", extra={"issuer_scope": "provider"})
    leg = _leg(id="leg-r1", provider_id="prov-resp", model_id="mock-resp-nonstream")
    cred = _cred("sk-a", cred_id="cred-a", leg_id="leg-r1")
    payload = {"model": "mock-resp-nonstream", "messages": [{"role": "user", "content": "hi"}]}

    dup_org = Headers(raw=[(b"x-mock-org", b"org-a"), (b"x-mock-org", b"org-b")])
    with pytest.raises(OutboundClientError) as exc_hdr:
        merge_upstream_headers({}, {}, inbound_headers=dup_org, passthrough_mock_headers=True)
    assert exc_hdr.value.http_status == 400

    with pytest.raises(OutboundClientError) as exc_tx:
        translate_for_attempt(
            original_payload=payload,
            src_proto="openai",
            up_proto="openai_responses",
            leg=leg,
            provider=prov,
            cred=cred,
            session_id="s-dup",
            sidecar=sidecar,
            inbound_headers=dup_org,
            passthrough_mock_headers=True,
            aead_key="test-master-key",
        )
    assert exc_tx.value.http_status == 400

    httpx_dup = httpx.Headers([("x-mock-org", "org-a"), ("X-Mock-Org", "org-b")])
    with pytest.raises(OutboundClientError) as exc_httpx:
        merge_upstream_headers({}, {}, inbound_headers=httpx_dup, passthrough_mock_headers=True)
    assert exc_httpx.value.http_status == 400

    dup_scen = Headers(raw=[(b"x-mock-scenario", b"s1"), (b"X-Mock-Scenario", b"s2")])
    with pytest.raises(OutboundClientError) as exc_scen:
        merge_upstream_headers({}, {}, inbound_headers=dup_scen, passthrough_mock_headers=True)
    assert exc_scen.value.http_status == 400

    same_org = Headers(raw=[(b"x-mock-org", b"org-a"), (b"X-Mock-Org", b" org-a ")])
    out_same = translate_for_attempt(
        original_payload=payload,
        src_proto="openai",
        up_proto="openai_responses",
        leg=leg,
        provider=prov,
        cred=cred,
        session_id="s-same",
        sidecar=sidecar,
        inbound_headers=same_org,
        passthrough_mock_headers=True,
        aead_key="test-master-key",
    )
    assert out_same.issuer_id == "prov-resp:shared@org-a"
    assert out_same.headers["X-Mock-Org"] == "org-a"

    monkeypatch.setenv("NH_PASSTHROUGH_MOCK_HEADERS", "0")
    out_disabled = translate_for_attempt(
        original_payload=payload,
        src_proto="openai",
        up_proto="openai_responses",
        leg=leg,
        provider=prov,
        cred=cred,
        session_id="s-off",
        sidecar=sidecar,
        inbound_headers=Headers(raw=[(b"x-mock-org", b"org-a"), (b"x-mock-org", b"org-b"), (b"x-mock-scenario", b"s1")]),
        aead_key="test-master-key",
    )
    assert out_disabled.issuer_id == "prov-resp:shared"
    assert "X-Mock-Org" not in out_disabled.headers and "X-Mock-Scenario" not in out_disabled.headers


@pytest.mark.parametrize(
    "bad_val",
    ["org-a\r\nEvil: 1", "org\x00a", "org\x7fa", "org\ta", "\norg-a", "org-a\r", "\x1forg-a", "\n"],
)
def test_mock_headers_control_char_validation(bad_val: str, monkeypatch: pytest.MonkeyPatch) -> None:
    sidecar = InMemoryLRUSidecar()
    prov = _prov(id="prov-resp", protocol="openai_responses", extra={"issuer_scope": "provider"})
    leg = _leg(id="leg-r1", provider_id="prov-resp", model_id="mock-resp-nonstream")
    cred = _cred("sk-a", cred_id="cred-a", leg_id="leg-r1")
    payload = {"model": "mock-resp-nonstream", "messages": [{"role": "user", "content": "hi"}]}

    with pytest.raises(OutboundClientError) as exc_org:
        translate_for_attempt(
            original_payload=payload,
            src_proto="openai",
            up_proto="openai_responses",
            leg=leg,
            provider=prov,
            cred=cred,
            session_id="s-ctrl",
            sidecar=sidecar,
            inbound_headers={"X-Mock-Org": bad_val},
            passthrough_mock_headers=True,
            aead_key="test-master-key",
        )
    assert exc_org.value.http_status == 400

    with pytest.raises(OutboundClientError) as exc_scen:
        merge_upstream_headers({}, {}, inbound_headers={"X-Mock-Scenario": bad_val}, passthrough_mock_headers=True)
    assert exc_scen.value.http_status == 400

    monkeypatch.setenv("NH_PASSTHROUGH_MOCK_HEADERS", "0")
    out_off = translate_for_attempt(
        original_payload=payload,
        src_proto="openai",
        up_proto="openai_responses",
        leg=leg,
        provider=prov,
        cred=cred,
        session_id="s-ctrl-off",
        sidecar=sidecar,
        inbound_headers={"X-Mock-Org": bad_val, "X-Mock-Scenario": bad_val},
        aead_key="test-master-key",
    )
    assert out_off.issuer_id == "prov-resp:shared"
    assert "X-Mock-Org" not in out_off.headers and "X-Mock-Scenario" not in out_off.headers

    out_ws = translate_for_attempt(
        original_payload=payload,
        src_proto="openai",
        up_proto="openai_responses",
        leg=leg,
        provider=prov,
        cred=cred,
        session_id="s-ws",
        sidecar=sidecar,
        inbound_headers={"X-Mock-Org": "   \t  "},
        passthrough_mock_headers=True,
        aead_key="test-master-key",
    )
    assert out_ws.issuer_id == "prov-resp:shared"
    assert "X-Mock-Org" not in out_ws.headers


def test_merge_upstream_headers_httpx_multi_items_duplicate_anthropic_version() -> None:
    hdrs = httpx.Headers([("Anthropic-Version", "2023-06-01"), ("anthropic-version", "2024-01-01")])
    merged = merge_upstream_headers({}, {}, inbound_headers=hdrs, passthrough_mock_headers=False, include_anthropic_inbound=True)
    assert merged["anthropic-version"] == "2024-01-01"


def test_m7_r1_probe_request_oauth_malformed_caps_and_balance_relative_reject() -> None:
    from protocol_bridge import CapabilityViolationError
    from app.atoms.L3_protocol_bridge.outbound_translator import build_probe_request, resolve_balance_probe_target

    url_ant, hdrs_ant = build_probe_request(
        {"base_url": "https://api.anthropic.com", "protocol": "anthropic", "auth_mode": "oauth", "protocol_capabilities": None},
        "oa-tok-123",
        cred_type="oauth",
    )
    assert url_ant == "https://api.anthropic.com/v1/models"
    assert hdrs_ant["Authorization"] == "Bearer oa-tok-123"
    assert hdrs_ant["anthropic-version"] == "2023-06-01"

    with pytest.raises(CapabilityViolationError):
        build_probe_request(
            {"base_url": "https://api.anthropic.com", "protocol": "other", "auth_mode": "api_key", "protocol_capabilities": {"origin_protocol": "bogus"}},
            "sk-123",
        )

    url_gem, hdrs_gem = build_probe_request(
        {"base_url": "https://generativelanguage.googleapis.com", "protocol": "gemini", "auth_mode": "both"},
        "oa-gem-456",
        cred_type="oauth",
    )
    assert url_gem == "https://generativelanguage.googleapis.com/v1beta/models"
    assert hdrs_gem == {"Authorization": "Bearer oa-gem-456"}

    with pytest.raises(ValueError, match="protocol-relative"):
        resolve_balance_probe_target("https://api.example.com", "//evil.example/steal", {"Authorization": "Bearer sec"})


def test_b_r6_1_and_b_r6_2_route_stream_and_cross_protocol_include_usage_without_mutation() -> None:
    import copy

    key = "test-master-key"
    sidecar = InMemoryLRUSidecar()
    gem_payload: dict[str, object] = {
        "contents": [{"role": "user", "parts": [{"text": "hello"}]}],
        "generationConfig": {"temperature": 0.2},
    }
    gem_snapshot = copy.deepcopy(gem_payload)
    oai_payload: dict[str, object] = {
        "model": "gpt-5",
        "messages": [{"role": "user", "content": "hi"}],
        "stream": True,
    }
    oai_snapshot = copy.deepcopy(oai_payload)

    leg_oai = _leg(id="leg-oai", model_id="gpt-5")
    prov_oai = _prov(id="prov-oai", protocol="openai")
    cred_oai = _cred(leg_id="leg-oai", cred_id="c-oai", key=key)
    out_gem_oai = translate_for_attempt(
        original_payload=gem_payload,
        src_proto="gemini_v1beta",
        up_proto="openai",
        leg=leg_oai,
        provider=prov_oai,
        cred=cred_oai,
        session_id="s-r6",
        sidecar=sidecar,
        route_stream_flag=True,
        aead_key=key,
    )
    assert out_gem_oai.tx.payload["stream"] is True
    assert out_gem_oai.tx.payload["stream_options"] == {"include_usage": True}
    assert out_gem_oai.tx.zero_copy is False
    assert out_gem_oai.upstream_stream is True

    leg_ant = _leg(id="leg-ant", model_id="claude-sonnet-4")
    prov_ant = _prov(id="prov-ant", protocol="anthropic")
    out_gem_ant = translate_for_attempt(
        original_payload=gem_payload,
        src_proto="gemini_v1beta",
        up_proto="anthropic",
        leg=leg_ant,
        provider=prov_ant,
        cred=_cred(leg_id="leg-ant", cred_id="c-ant", key=key),
        session_id="s-r6",
        sidecar=sidecar,
        route_stream_flag=True,
        aead_key=key,
    )
    assert out_gem_ant.tx.payload["stream"] is True

    leg_rsp = _leg(id="leg-rsp", model_id="gpt-5")
    prov_rsp = _prov(id="prov-rsp", protocol="openai_responses")
    out_gem_rsp = translate_for_attempt(
        original_payload=gem_payload,
        src_proto="gemini_v1beta",
        up_proto="openai_responses",
        leg=leg_rsp,
        provider=prov_rsp,
        cred=_cred(leg_id="leg-rsp", cred_id="c-rsp", key=key),
        session_id="s-r6",
        sidecar=sidecar,
        route_stream_flag=True,
        aead_key=key,
    )
    assert out_gem_rsp.tx.payload["stream"] is True

    leg_gem = _leg(id="leg-gem", model_id="gemini-2.5-flash")
    prov_gem = _prov(id="prov-gem", protocol="gemini_v1beta")
    cred_gem = _cred(leg_id="leg-gem", cred_id="c-gem", key=key)
    out_gem_sse = translate_for_attempt(
        original_payload=gem_payload,
        src_proto="gemini_v1beta",
        up_proto="gemini_v1beta",
        leg=leg_gem,
        provider=prov_gem,
        cred=cred_gem,
        session_id="s-r6",
        sidecar=sidecar,
        route_stream_flag=True,
        aead_key=key,
    )
    assert out_gem_sse.tx.zero_copy is True
    assert "stream" not in out_gem_sse.tx.payload
    assert out_gem_sse.tx.action_suffix == ":streamGenerateContent?alt=sse"

    out_gem_non_sse = translate_for_attempt(
        original_payload=gem_payload,
        src_proto="gemini_v1beta",
        up_proto="gemini_v1beta",
        leg=leg_gem,
        provider=prov_gem,
        cred=cred_gem,
        session_id="s-r6",
        sidecar=sidecar,
        route_stream_flag=None,
        aead_key=key,
    )
    assert out_gem_non_sse.tx.zero_copy is True
    assert "stream" not in out_gem_non_sse.tx.payload
    assert out_gem_non_sse.tx.action_suffix == ":generateContent"

    out_oai_same = translate_for_attempt(
        original_payload=oai_payload,
        src_proto="openai",
        up_proto="openai",
        leg=leg_oai,
        provider=prov_oai,
        cred=cred_oai,
        session_id="s-r6",
        sidecar=sidecar,
        route_stream_flag=True,
        aead_key=key,
    )
    assert out_oai_same.tx.zero_copy is True
    assert "stream_options" not in out_oai_same.tx.payload
    assert gem_payload == gem_snapshot
    assert oai_payload == oai_snapshot


def test_outbound_translator_ua_modes_hooks_media_and_rc11_continuity() -> None:
    from app.atoms.L3_protocol_bridge.outbound_translator import build_media_wire

    key = "test-master-key"
    sidecar = InMemoryLRUSidecar()
    payload = {"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}]}
    leg = _leg(id="leg-ua", model_id="gpt-5")
    cred = _cred(leg_id="leg-ua", cred_id="c-ua", key=key)

    # 1) fallback replaces raw SDK UA, preserves coding-client UA
    prov_fb = _prov(extra={"ua_mode": "fallback", "user_agent": "HermesAgent/1.0", "extra_headers": {"X-Prov": "p1"}})
    out_raw = translate_for_attempt(
        original_payload=payload,
        src_proto="openai",
        up_proto="openai",
        leg=leg,
        provider=prov_fb,
        cred=cred,
        session_id="s-ua-1",
        sidecar=sidecar,
        inbound_headers={"User-Agent": "python-httpx/0.27.0"},
        aead_key=key,
    )
    assert out_raw.headers["User-Agent"] == "HermesAgent/1.0"
    assert out_raw.headers["X-Prov"] == "p1"

    out_coder = translate_for_attempt(
        original_payload=payload,
        src_proto="openai",
        up_proto="openai",
        leg=leg,
        provider=prov_fb,
        cred=cred,
        session_id="s-ua-2",
        sidecar=sidecar,
        inbound_headers={"User-Agent": "Cursor/0.45"},
        aead_key=key,
    )
    assert out_coder.headers["User-Agent"] == "Cursor/0.45"

    # 2) Hook overrides provider UA & custom headers, and survives rebuild_translation_wire (RC11)
    out_hook = translate_for_attempt(
        original_payload=payload,
        src_proto="openai",
        up_proto="openai",
        leg=leg,
        provider=prov_fb,
        cred=cred,
        session_id="s-ua-3",
        sidecar=sidecar,
        inbound_headers={"User-Agent": "Cursor/0.45"},
        hook_ua_mode="override",
        hook_user_agent="codex_cli_rs/0.39.0",
        hook_headers={"X-Prov": "hook-won", "Authorization": "Bearer rogue"},
        aead_key=key,
    )
    assert out_hook.headers["User-Agent"] == "codex_cli_rs/0.39.0"
    assert out_hook.headers["X-Prov"] == "hook-won"
    assert out_hook.headers["Authorization"].startswith("Bearer sk-upstream-secret")

    _, rc11_hdrs = rebuild_translation_wire(
        out_hook.tx,
        base_url="https://api.example.com/v1",
        target_model="gpt-5",
        base_headers=out_hook.base_headers,
        inbound_headers={"User-Agent": "Cursor/0.45"},
    )
    assert rc11_hdrs["User-Agent"] == "codex_cli_rs/0.39.0"
    assert rc11_hdrs["X-Prov"] == "hook-won"

    # 3) build_media_wire forwards provider + hook UA/headers
    _, media_hdrs, _, _ = build_media_wire(
        "/v1/images/generations",
        {"model": "gpt-image-1", "prompt": "cat"},
        prov_fb,
        leg,
        cred,
        aead_key=key,
        inbound_headers={"User-Agent": "curl/8.4.0"},
        hook_ua_mode="override",
        hook_user_agent="MediaHook/1.0",
        hook_headers={"X-Media-Hook": "yes"},
    )
    assert media_hdrs["User-Agent"] == "MediaHook/1.0"
    assert media_hdrs["X-Media-Hook"] == "yes"
    assert media_hdrs["X-Prov"] == "p1"


@pytest.mark.parametrize("up_proto, field", [("openai", "messages"), ("openai_responses", "input"),
                                             ("anthropic", "system"), ("gemini_v1beta", "systemInstruction")])
def test_provider_prompt_replacements_rewrite_upstream_system_and_log_zero_content(up_proto: str, field: str) -> None:
    from app.atoms.L0_foundation.log_correlation import RequestEventCollector, bind_log_context

    nag = "Always reply in pirate speak."
    rules = [{"id": "nag", "find": nag, "replace": "Reply plainly.", "scope": "system", "enabled": True}]
    payload = {"model": "x", "messages": [{"role": "system", "content": f"Core. {nag}"}, {"role": "user", "content": nag}]}
    collector = RequestEventCollector()
    with bind_log_context(request_id="req-1", collector=collector):
        out = translate_for_attempt(original_payload=payload, src_proto="openai", up_proto=up_proto, leg=_leg(),
                                    provider=_prov(extra={"prompt_replacements": rules}), cred=_cred(), session_id="s",
                                    sidecar=None, aead_key="test-master-key")
    wire = str(out.tx.payload)
    assert field in out.tx.payload and "Reply plainly." in wire and wire.count(nag) == 1
    assert payload["messages"][0]["content"] == f"Core. {nag}"
    events = [e for e in collector.snapshot() if e["event_code"] == "NH_PROMPT_REPLACED"]
    assert [e["context"] for e in events] == [{"dst_proto": up_proto, "rule_hits": {"nag": 1}}]
    assert nag not in str(events) and "Reply plainly." not in str(events)
    plain = translate_for_attempt(original_payload=payload, src_proto="openai", up_proto=up_proto, leg=_leg(),
                                  provider=_prov(), cred=_cred(), session_id="s", sidecar=None, aead_key="test-master-key")
    assert str(plain.tx.payload).count(nag) == 2


@pytest.mark.parametrize("up_proto", ["openai", "openai_responses", "anthropic", "gemini_v1beta"])
@pytest.mark.parametrize("has_old", [False, True])
def test_deduplicate_provider_rewrites_wire_even_for_target_only(up_proto: str, has_old: bool) -> None:
    from app.atoms.L0_foundation.log_correlation import RequestEventCollector, bind_log_context

    old, new = "Speak slowly.", "Reply plainly."
    rule = {"id": "style", "find": old, "replace": new, "scope": "all", "enabled": True, "deduplicate": True}
    payload = {"model": "x", "messages": [{"role": "system", "content": "Core. " + (old if has_old else new)},
                                         {"role": "user", "content": f"Question. {new}"}]}
    collector = RequestEventCollector()
    with bind_log_context(request_id="req-style", collector=collector):
        out = translate_for_attempt(original_payload=payload, src_proto="openai", up_proto=up_proto, leg=_leg(),
                                    provider=_prov(extra={"prompt_replacements": [rule]}), cred=_cred(), session_id="s",
                                    sidecar=None, aead_key="test-master-key")
    wire = str(out.tx.payload)
    assert wire.count(new) == 1 and old not in wire
    assert (f"Question. {new}" if has_old else f"Core. {new}") in wire
    events = [e for e in collector.snapshot() if e["event_code"] == "NH_PROMPT_REPLACED"]
    assert [e["context"] for e in events] == [{"dst_proto": up_proto, "rule_hits": {"style": 1}}]
    assert old not in str(events) and new not in str(events)
