"""Tier 1 Opaque-Box E2E Tests (v0.4.8): Provider UA Policy, 403 client_not_allowed & Key Reactivation.

Covers:
- E1: Provider UA 3-Mode Policy (`passthrough`, `fallback`, `override`) & Custom Headers (6 tests)
- E2: `403 client_not_allowed` Script Stop/Failover & Key Preservation (6 tests)
- E3: Key Reactivation (`dead`/`cooldown` -> `active`, `disabled` status, auto-reactivate on 200 probe) (6 tests)
"""
from __future__ import annotations

import json
from typing import Any

from tests.e2e.conftest import (
    assert_cli_envelope,
    commit_routing_ops_http,
    extract_id,
    reload_app_snapshot,
    seed_client_http,
    seed_key_http,
    seed_leg_http,
    seed_provider_http,
    seed_proxy_route_http,
    send_chat_proxy_http,
)


def _get_provider_from_catalog(client: Any, provider_id: str) -> dict[str, Any]:
    cat = client.get("/api/routing/catalog")
    assert cat.status_code == 200, cat.text
    prov = next((p for p in cat.json()["providers"] if p["id"] == provider_id), None)
    assert prov is not None, f"Provider {provider_id!r} not found in catalog"
    return prov


def _get_provider_extra(prov: dict[str, Any]) -> dict[str, Any]:
    extra = prov.get("extra")
    if isinstance(extra, dict):
        return extra
    return {
        k: prov[k]
        for k in ("ua_mode", "user_agent", "extra_headers", "headers")
        if k in prov
    }


def _get_key_from_catalog(client: Any, leg_id: str, cred_id: str) -> dict[str, Any]:
    cat = client.get("/api/routing/catalog")
    assert cat.status_code == 200, cat.text
    leg = next((lg for lg in cat.json()["legs"] if lg["id"] == leg_id), None)
    assert leg is not None, f"Leg {leg_id!r} not found in catalog"
    cred = next((c for c in leg["credentials"] if c["id"] == cred_id), None)
    assert cred is not None, f"Credential {cred_id!r} not found on leg {leg_id!r}"
    return cred


def _seed_multi_leg_chain(
    app_client: Any,
    mock_upstream: Any,
    *,
    prefix: str,
    leg1_keys: tuple[str, ...] = ("sk-leg1-k1",),
    leg2_keys: tuple[str, ...] = ("sk-leg2-k1",),
    p1_extra: dict[str, Any] | None = None,
    p2_extra: dict[str, Any] | None = None,
    leg1_error_script: Any = None,
) -> dict[str, Any]:
    p1 = extract_id(
        seed_provider_http(
            app_client,
            name=f"{prefix}-P1",
            prefix="A",
            base_url=mock_upstream.base_url,
            protocol="openai",
            **(p1_extra or {}),
        ),
        "provider",
    )
    p2 = extract_id(
        seed_provider_http(
            app_client,
            name=f"{prefix}-P2",
            prefix="B",
            base_url=mock_upstream.base_url,
            protocol="openai",
            **(p2_extra or {}),
        ),
        "provider",
    )
    l1 = extract_id(
        seed_leg_http(app_client, provider_id=p1, leg_id=f"{prefix}-L1", model_id="gpt-5", name=f"{prefix}-L1"),
        "leg",
    )
    l2 = extract_id(
        seed_leg_http(app_client, provider_id=p2, leg_id=f"{prefix}-L2", model_id="gpt-5-mini", name=f"{prefix}-L2"),
        "leg",
    )
    k1_ids = [
        extract_id(
            seed_key_http(app_client, leg_id=l1, secret=sec, label=f"K1-{i}", sort_order=i + 1),
            "credential",
            "key",
        )
        for i, sec in enumerate(leg1_keys)
    ]
    k2_ids = [
        extract_id(
            seed_key_http(app_client, leg_id=l2, secret=sec, label=f"K2-{i}", sort_order=i + 1),
            "credential",
            "key",
        )
        for i, sec in enumerate(leg2_keys)
    ]

    tpl_id = f"tpl-{prefix.lower()}"
    ops: list[tuple[str, dict[str, Any]]] = [
        ("create_template", {"id": tpl_id, "name": f"{prefix}Chain"}),
        ("add_leg", {"template_id": tpl_id, "leg_id": l1}),
        ("add_leg", {"template_id": tpl_id, "leg_id": l2}),
    ]
    if leg1_error_script is not None:
        ops.append(("set_error_script", {"leg_id": l1, "preset": "custom", "rules": leg1_error_script}))
    commit_routing_ops_http(app_client, ops=ops, summary=f"Seed {prefix}")
    cli = seed_client_http(app_client, name=f"{prefix}Client", text_tool_template=tpl_id)
    return {
        "p1": p1,
        "p2": p2,
        "l1": l1,
        "l2": l2,
        "k1_ids": k1_ids,
        "k2_ids": k2_ids,
        "template_id": tpl_id,
        "client_id": cli["id"],
        "client_token": cli["token"],
    }


# ===========================================================================
# E1 — Provider UA 3-Mode Policy & Custom Headers (6 tests)
# ===========================================================================


def test_v048_t1_e1_provider_ua_passthrough_default_and_absent_fallback(app_client, mock_upstream) -> None:
    prov = seed_provider_http(
        app_client,
        name="PassUAProv",
        prefix="U",
        base_url=mock_upstream.base_url,
        protocol="openai",
        extra={"user_agent": "FallbackAgent/1.0"},
    )
    pid = extract_id(prov, "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")
    seed_key_http(app_client, leg_id=lid, secret="sk-e1-pass-1111")
    commit_routing_ops_http(
        app_client,
        ops=[("create_template", {"id": "tpl-e1-pass", "name": "E1Pass"}), ("add_leg", {"template_id": "tpl-e1-pass", "leg_id": lid})],
    )
    cli = seed_client_http(app_client, name="E1PassCli", text_tool_template="tpl-e1-pass")

    # 1. Default ua_mode ("passthrough"): inbound coding-client UA is preserved upstream
    r1 = send_chat_proxy_http(app_client, cli["token"], user_agent="Cursor/0.48.0", prompt="hello 1")
    assert r1.status_code == 200, r1.text
    req1 = mock_upstream.last_request("openai")
    assert req1 is not None and req1.headers_lower.get("user-agent") == "Cursor/0.48.0"

    # 2. Absent inbound User-Agent falls back to configured `user_agent`
    mock_upstream.clear()
    r2 = send_chat_proxy_http(app_client, cli["token"], omit_user_agent=True, prompt="hello 2")
    assert r2.status_code == 200, r2.text
    req2 = mock_upstream.last_request("openai")
    assert req2 is not None and req2.headers_lower.get("user-agent") == "FallbackAgent/1.0"


def test_v048_t1_e1_provider_ua_fallback_keeps_coding_client_replaces_raw_sdk(app_client, mock_upstream) -> None:
    prov = seed_provider_http(
        app_client,
        name="FallbackUAProv",
        prefix="F",
        base_url=mock_upstream.base_url,
        protocol="openai",
        extra={"ua_mode": "fallback", "user_agent": "HermesCoder/1.0"},
    )
    pid = extract_id(prov, "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")
    seed_key_http(app_client, leg_id=lid, secret="sk-e1-fall-1111")
    commit_routing_ops_http(
        app_client,
        ops=[("create_template", {"id": "tpl-e1-fall", "name": "E1Fall"}), ("add_leg", {"template_id": "tpl-e1-fall", "leg_id": lid})],
    )
    cli = seed_client_http(app_client, name="E1FallCli", text_tool_template="tpl-e1-fall")

    # Coding client UA is kept intact
    r_keep = send_chat_proxy_http(app_client, cli["token"], user_agent="ClaudeCode/1.0")
    assert r_keep.status_code == 200, r_keep.text
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "ClaudeCode/1.0"

    # Raw HTTP/SDK UAs are replaced with configured `user_agent`
    for raw_ua in ("python-httpx/0.27.2", "openai/python 1.50.0", "curl/8.4.0"):
        mock_upstream.clear()
        r_rep = send_chat_proxy_http(app_client, cli["token"], user_agent=raw_ua)
        assert r_rep.status_code == 200, r_rep.text
        assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "HermesCoder/1.0"


def test_v048_t1_e1_provider_ua_override_always_replaces_client_ua(app_client, mock_upstream) -> None:
    prov = seed_provider_http(
        app_client,
        name="OverrideUAProv",
        prefix="O",
        base_url=mock_upstream.base_url,
        protocol="openai",
        ua_mode="override",
        user_agent="codex_cli_rs/0.39.0",
    )
    pid = extract_id(prov, "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")
    seed_key_http(app_client, leg_id=lid, secret="sk-e1-ovr-1111")
    commit_routing_ops_http(
        app_client,
        ops=[("create_template", {"id": "tpl-e1-ovr", "name": "E1Ovr"}), ("add_leg", {"template_id": "tpl-e1-ovr", "leg_id": lid})],
    )
    cli = seed_client_http(app_client, name="E1OvrCli", text_tool_template="tpl-e1-ovr")
    tok = cli["token"]

    # /v1/chat/completions
    r1 = send_chat_proxy_http(app_client, tok, user_agent="Cursor/0.99")
    assert r1.status_code == 200, r1.text
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "codex_cli_rs/0.39.0"

    # /v1/messages (Anthropic inbound -> OpenAI outbound)
    mock_upstream.clear()
    r2 = app_client.post(
        "/v1/messages",
        headers={"x-api-key": tok, "anthropic-version": "2023-06-01", "User-Agent": "ClaudeCode/2.0"},
        json={"model": "claude-sonnet-4", "max_tokens": 128, "messages": [{"role": "user", "content": "hi"}], "stream": False},
    )
    assert r2.status_code == 200, r2.text
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "codex_cli_rs/0.39.0"

    # /v1/responses (Responses inbound -> OpenAI outbound)
    mock_upstream.clear()
    r3 = app_client.post(
        "/v1/responses",
        headers={"Authorization": f"Bearer {tok}", "User-Agent": "OpenAI/JS 4.0"},
        json={"model": "gpt-5", "store": False, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "hi"}]}]},
    )
    assert r3.status_code == 200, r3.text
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "codex_cli_rs/0.39.0"


def test_v048_t1_e1_provider_extra_headers_forwarded_and_probe_uses_ua_policy(app_client, mock_upstream) -> None:
    prov = seed_provider_http(
        app_client,
        name="ProbeHdrProv",
        prefix="H",
        base_url=mock_upstream.base_url,
        protocol="openai",
        extra={
            "ua_mode": "override",
            "user_agent": "ProbeAgent/2.0",
            "extra_headers": {"X-Custom-Tenant": "xingchi-lab", "X-App-Channel": "desktop"},
        },
    )
    pid = extract_id(prov, "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")
    kid = extract_id(seed_key_http(app_client, leg_id=lid, secret="sk-e1-hdr-1111"), "credential", "key")
    commit_routing_ops_http(
        app_client,
        ops=[("create_template", {"id": "tpl-e1-hdr", "name": "E1Hdr"}), ("add_leg", {"template_id": "tpl-e1-hdr", "leg_id": lid})],
    )
    cli = seed_client_http(app_client, name="E1HdrCli", text_tool_template="tpl-e1-hdr")

    # 1. Provider probe (/v1/models)
    p_resp = app_client.post(f"/api/providers/{pid}/probe", json={})
    assert p_resp.status_code == 200, p_resp.text
    probe_req = mock_upstream.last_request("models")
    assert probe_req is not None
    assert probe_req.headers_lower.get("user-agent") == "ProbeAgent/2.0"
    assert probe_req.headers_lower.get("x-custom-tenant") == "xingchi-lab"
    assert probe_req.headers_lower.get("x-app-channel") == "desktop"

    # 2. Key test (/v1/models)
    mock_upstream.clear()
    k_resp = app_client.post(f"/api/keys/{kid}/test", json={})
    assert k_resp.status_code == 200, k_resp.text
    k_req = mock_upstream.last_request("models")
    assert k_req is not None
    assert k_req.headers_lower.get("user-agent") == "ProbeAgent/2.0"
    assert k_req.headers_lower.get("x-custom-tenant") == "xingchi-lab"

    # 3. Runtime proxy
    mock_upstream.clear()
    r_proxy = send_chat_proxy_http(app_client, cli["token"], user_agent="python-requests/2.31")
    assert r_proxy.status_code == 200, r_proxy.text
    px_req = mock_upstream.last_request("openai")
    assert px_req is not None
    assert px_req.headers_lower.get("user-agent") == "ProbeAgent/2.0"
    assert px_req.headers_lower.get("x-custom-tenant") == "xingchi-lab"
    assert px_req.headers_lower.get("x-app-channel") == "desktop"


def test_v048_t1_e1_provider_rest_patch_top_level_and_nested_extra_partial_merge(app_client, mock_upstream) -> None:
    prov = seed_provider_http(
        app_client,
        name="PartialMergeProv",
        prefix="M",
        base_url=mock_upstream.base_url,
        protocol="openai",
        extra={"issuer_scope": "enterprise-eu", "ua_mode": "passthrough"},
    )
    pid = extract_id(prov, "provider")

    # Top-level convenience keys merge without clobbering `issuer_scope`
    r1 = app_client.patch(
        f"/api/providers/{pid}",
        json={"ua_mode": "override", "user_agent": "MergeAgent/1.0", "extra_headers": {"X-Merge": "one"}},
    )
    assert r1.status_code == 200, r1.text
    extra1 = _get_provider_extra(_get_provider_from_catalog(app_client, pid))
    assert extra1.get("issuer_scope") == "enterprise-eu"
    assert extra1.get("ua_mode") == "override"
    assert extra1.get("user_agent") == "MergeAgent/1.0"
    assert extra1.get("extra_headers", {}).get("X-Merge") == "one" or extra1.get("headers", {}).get("X-Merge") == "one"

    # Nested `extra` update preserves `issuer_scope` and `user_agent` when only updating `ua_mode`
    r2 = app_client.patch(f"/api/providers/{pid}", json={"extra": {"ua_mode": "fallback"}})
    assert r2.status_code == 200, r2.text
    extra2 = _get_provider_extra(_get_provider_from_catalog(app_client, pid))
    assert extra2.get("issuer_scope") == "enterprise-eu"
    assert extra2.get("ua_mode") == "fallback"
    assert extra2.get("user_agent") == "MergeAgent/1.0"


def test_v048_t1_e1_cli_provider_add_and_update_ua_and_headers_parity(app_client, isolated_env, run_nhctl, mock_upstream) -> None:
    c_add, p_add, o_add, e_add = run_nhctl(
        [
            "provider",
            "add",
            "--id",
            "prov-cli-ua",
            "--name",
            "CliUaProv",
            "--prefix",
            "C",
            "--base-url",
            mock_upstream.base_url,
            "--protocol",
            "openai",
            "--ua-mode",
            "fallback",
            "--user-agent",
            "CliAgent/1.0",
            "--headers-json",
            '{"X-Cli-Src":"add"}',
            "--json",
        ]
    )
    assert_cli_envelope(c_add, p_add, o_add, e_add)

    assert_cli_envelope(*run_nhctl(["leg", "add", "--id", "C-UA-1", "--provider", "prov-cli-ua", "--name", "C-UA-1", "--model", "gpt-5", "--json"]))
    assert_cli_envelope(*run_nhctl(["key", "add", "--leg", "C-UA-1", "--type", "api_key", "--label", "K1", "--secret", "sk-cli-ua-1111", "--json"]))

    v0 = assert_cli_envelope(*run_nhctl(["state", "show", "--json"]))["data"]["version"]
    did = assert_cli_envelope(*run_nhctl(["draft", "create", "--base-version", str(v0), "--json"]))["data"]["draft_id"]
    assert_cli_envelope(*run_nhctl(["draft", "template", "create", did, "--id", "tpl-cli-ua", "--name", "CliUaTpl", "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "leg", "add", did, "--template", "tpl-cli-ua", "--leg", "C-UA-1", "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "commit", did, "--base-version", str(v0), "--summary", "CLI UA route", "--json"]))

    cli_res = assert_cli_envelope(*run_nhctl(["client", "add", "--name", "CliUaBot", "--template", "tpl-cli-ua", "--json"]))["data"]
    tok = cli_res.get("token") or cli_res["client"]["token"]

    # Update via `nhctl provider update` to override mode + new header
    c_upd, p_upd, o_upd, e_upd = run_nhctl(
        [
            "provider",
            "update",
            "prov-cli-ua",
            "--ua-mode",
            "override",
            "--user-agent",
            "CliAgent/2.0",
            "--headers-json",
            '{"X-Cli-Src":"updated"}',
            "--json",
        ]
    )
    assert_cli_envelope(c_upd, p_upd, o_upd, e_upd)

    reload_app_snapshot(app_client, isolated_env)
    extra = _get_provider_extra(_get_provider_from_catalog(app_client, "prov-cli-ua"))
    assert extra.get("ua_mode") == "override"
    assert extra.get("user_agent") == "CliAgent/2.0"

    r_px = send_chat_proxy_http(app_client, tok, user_agent="Cursor/0.1")
    assert r_px.status_code == 200, r_px.text
    up_req = mock_upstream.last_request("openai")
    assert up_req is not None
    assert up_req.headers_lower.get("user-agent") == "CliAgent/2.0"
    assert up_req.headers_lower.get("x-cli-src") == "updated"


# ===========================================================================
# E2 — 403 client_not_allowed Script Stop/Failover (6 tests)
# ===========================================================================


def test_v048_t1_e2_403_client_not_allowed_standard_stops_without_killing_keys(app_client, mock_upstream) -> None:
    chain = _seed_multi_leg_chain(
        app_client, mock_upstream, prefix="E2Stop", leg1_keys=("sk-leg1-k1", "sk-leg1-k2"),
    )
    mock_upstream.set_default(
        "openai", status_code=403,
        json_body={"error": {"code": "client_not_allowed", "message": "Client is not allowed"}},
    )

    for _ in range(3):
        resp = send_chat_proxy_http(app_client, chain["client_token"])
        assert resp.status_code == 403, resp.text
        assert "client_not_allowed" in resp.text

    assert [req.org_key for req in mock_upstream.requests] == ["sk-leg1-k1"] * 3
    for kid in chain["k1_ids"]:
        assert _get_key_from_catalog(app_client, chain["l1"], kid)["status"] == "active"
    assert _get_key_from_catalog(app_client, chain["l2"], chain["k2_ids"][0])["status"] == "active"


def test_v048_t1_e2_403_client_not_allowed_fails_over_without_killing_key(app_client, mock_upstream) -> None:
    chain = _seed_multi_leg_chain(
        app_client, mock_upstream, prefix="E2Fail",
        leg1_error_script={"4xx": [{"action": "next_leg"}]},
    )
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 403, "json_body": {"error": {"code": "client_not_allowed", "message": "Client is not allowed"}}},
            {"text": "leg2-ok"},
        ],
    )

    resp = send_chat_proxy_http(app_client, chain["client_token"], prompt="hello")
    assert resp.status_code == 200, resp.text
    assert resp.json()["choices"][0]["message"]["content"] == "leg2-ok"
    assert len(mock_upstream.requests) == 2
    assert mock_upstream.requests[0].org_key == "sk-leg1-k1"
    assert mock_upstream.requests[1].org_key == "sk-leg2-k1"

    k1 = _get_key_from_catalog(app_client, chain["l1"], chain["k1_ids"][0])
    assert k1["status"] == "active"


def test_v048_t1_e2_403_client_not_allowed_does_not_burn_second_key_on_same_leg(app_client, mock_upstream) -> None:
    chain = _seed_multi_leg_chain(
        app_client,
        mock_upstream,
        prefix="E2NoBurn",
        leg1_keys=("sk-leg1-k1", "sk-leg1-k2"),
        leg1_error_script={"4xx": [{"action": "next_leg"}]},
    )
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 403, "json_body": {"error": {"code": "client_not_allowed", "message": "client_not_allowed"}}},
            {"text": "straight-to-leg2"},
        ],
    )

    resp = send_chat_proxy_http(app_client, chain["client_token"])
    assert resp.status_code == 200, resp.text
    assert len(mock_upstream.requests) == 2
    called_keys = [r.org_key for r in mock_upstream.requests]
    assert called_keys == ["sk-leg1-k1", "sk-leg2-k1"], f"Second key on Leg 1 must NOT be burned: {called_keys}"

    for kid in chain["k1_ids"]:
        assert _get_key_from_catalog(app_client, chain["l1"], kid)["status"] == "active"


def test_v048_t1_e2_403_client_not_allowed_detected_in_message_field_case_insensitive(app_client, mock_upstream) -> None:
    chain = _seed_multi_leg_chain(
        app_client, mock_upstream, prefix="E2MsgCase",
        leg1_error_script={"4xx": [{"action": "next_leg"}]},
    )
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 403, "json_body": {"error": {"type": "permission_error", "message": "Denied: CLIENT_NOT_ALLOWED by upstream policy"}}},
            {"text": "recovered-leg2"},
        ],
    )

    resp = send_chat_proxy_http(app_client, chain["client_token"])
    assert resp.status_code == 200, resp.text
    assert _get_key_from_catalog(app_client, chain["l1"], chain["k1_ids"][0])["status"] == "active"

    logs = app_client.get("/api/logs/requests?page=1&page_size=10").json()["items"]
    assert len(logs) >= 1
    assert logs[0]["outcome_category"] == "recovered"


def test_v048_t1_e2_403_client_not_allowed_on_all_legs_returns_error_preserving_keys(app_client, mock_upstream) -> None:
    chain = _seed_multi_leg_chain(
        app_client,
        mock_upstream,
        prefix="E2AllLegs",
        leg1_keys=("sk-leg1-a", "sk-leg1-b"),
        leg2_keys=("sk-leg2-a",),
        leg1_error_script={"4xx": [{"action": "next_leg"}]},
    )
    mock_upstream.set_default(
        "openai",
        status_code=403,
        json_body={"error": {"code": "client_not_allowed", "message": "client_not_allowed"}},
    )

    resp = send_chat_proxy_http(app_client, chain["client_token"])
    assert resp.status_code >= 400
    assert len(mock_upstream.requests) == 2

    for kid in chain["k1_ids"]:
        assert _get_key_from_catalog(app_client, chain["l1"], kid)["status"] == "active"
    for kid in chain["k2_ids"]:
        assert _get_key_from_catalog(app_client, chain["l2"], kid)["status"] == "active"


def test_v048_t1_e2_generic_403_without_client_not_allowed_rotates_and_marks_dead(app_client, mock_upstream) -> None:
    chain = _seed_multi_leg_chain(
        app_client,
        mock_upstream,
        prefix="E2Gen403",
        leg1_keys=("sk-leg1-bad", "sk-leg1-good"),
    )
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 403, "json_body": {"error": {"code": "invalid_api_key", "message": "Invalid API key provided"}}},
            {"text": "k2-on-leg1-ok"},
        ],
    )

    resp = send_chat_proxy_http(app_client, chain["client_token"])
    assert resp.status_code == 200, resp.text
    assert [r.org_key for r in mock_upstream.requests] == ["sk-leg1-bad", "sk-leg1-good"]
    assert _get_key_from_catalog(app_client, chain["l1"], chain["k1_ids"][0])["status"] == "dead"
    assert _get_key_from_catalog(app_client, chain["l1"], chain["k1_ids"][1])["status"] == "active"


# ===========================================================================
# E3 — Key Reactivation & `disabled` Status (6 tests)
# ===========================================================================


def test_v048_t1_e3_patch_key_dead_to_active_clears_error_and_reloads_snapshot(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="E3DeadCli", template_name="E3DeadTpl", secret="sk-e3-dead-1111")
    mock_upstream.enqueue("openai", {"status_code": 401, "json_body": {"error": {"message": "Invalid key"}}})
    r_fail = send_chat_proxy_http(app_client, seeded["client_token"])
    assert r_fail.status_code >= 400

    dead_key = _get_key_from_catalog(app_client, seeded["leg_id"], seeded["cred_id"])
    assert dead_key["status"] == "dead"
    assert dead_key.get("last_error")

    patch_resp = app_client.patch(f"/api/keys/{seeded['cred_id']}", json={"status": "active"})
    assert patch_resp.status_code == 200, patch_resp.text

    active_key = _get_key_from_catalog(app_client, seeded["leg_id"], seeded["cred_id"])
    assert active_key["status"] == "active"
    assert (active_key.get("last_error") or "") == ""
    assert float(active_key.get("cooldown_until") or 0.0) <= 0.0

    mock_upstream.clear()
    r_ok = send_chat_proxy_http(app_client, seeded["client_token"])
    assert r_ok.status_code == 200, r_ok.text
    assert mock_upstream.last_request("openai").org_key == "sk-e3-dead-1111"


def test_v048_t1_e3_patch_key_cooldown_to_active_clears_cooldown_and_resumes(app_client, mock_upstream) -> None:
    chain = _seed_multi_leg_chain(
        app_client,
        mock_upstream,
        prefix="E3Cool",
        leg1_keys=("sk-cool-k1",),
        leg1_error_script={"429": [{"action": "cooldown_key", "seconds": 60}, {"action": "next_leg"}], "5xx": [{"action": "next_leg"}], "timeout": [{"action": "next_leg"}], "stream_error": [{"action": "stop"}], "key_exhausted": [{"action": "next_leg"}], "4xx": [{"action": "stop"}]},
    )
    mock_upstream.script_responses("openai", [{"status_code": 429, "json_body": {"error": {"message": "Rate limit"}}}, {"text": "leg2-ok"}])
    assert send_chat_proxy_http(app_client, chain["client_token"]).status_code == 200

    k1_cd = _get_key_from_catalog(app_client, chain["l1"], chain["k1_ids"][0])
    assert k1_cd["status"] == "cooldown"
    assert float(k1_cd.get("cooldown_until") or 0.0) > 0.0

    patch_resp = app_client.patch(f"/api/keys/{chain['k1_ids'][0]}", json={"status": "active"})
    assert patch_resp.status_code == 200, patch_resp.text

    k1_act = _get_key_from_catalog(app_client, chain["l1"], chain["k1_ids"][0])
    assert k1_act["status"] == "active"
    assert float(k1_act.get("cooldown_until") or 0.0) <= 0.0
    assert (k1_act.get("last_error") or "") == ""

    mock_upstream.clear()
    assert send_chat_proxy_http(app_client, chain["client_token"]).status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-cool-k1"


def test_v048_t1_e3_patch_key_disabled_skips_key_and_reenable_restores(app_client, mock_upstream) -> None:
    chain = _seed_multi_leg_chain(
        app_client,
        mock_upstream,
        prefix="E3Dis",
        leg1_keys=("sk-dis-k1", "sk-dis-k2"),
    )
    k1_id = chain["k1_ids"][0]
    assert app_client.patch(f"/api/keys/{k1_id}", json={"status": "disabled"}).status_code == 200
    assert _get_key_from_catalog(app_client, chain["l1"], k1_id)["status"] == "disabled"

    # Disabled K1 is skipped; K2 handles request
    r1 = send_chat_proxy_http(app_client, chain["client_token"])
    assert r1.status_code == 200, r1.text
    assert mock_upstream.last_request("openai").org_key == "sk-dis-k2"

    # Re-enable K1 -> K1 resumes handling requests
    assert app_client.patch(f"/api/keys/{k1_id}", json={"status": "active"}).status_code == 200
    mock_upstream.clear()
    r2 = send_chat_proxy_http(app_client, chain["client_token"])
    assert r2.status_code == 200, r2.text
    assert mock_upstream.last_request("openai").org_key == "sk-dis-k1"


def test_v048_t1_e3_post_key_test_200_auto_reactivates_dead_key(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="E3TestReact", template_name="E3TestReactTpl", secret="sk-react-1111")
    mock_upstream.enqueue("openai", {"status_code": 401, "json_body": {"error": {"message": "Revoked temporarily"}}})
    assert send_chat_proxy_http(app_client, seeded["client_token"]).status_code >= 400
    assert _get_key_from_catalog(app_client, seeded["leg_id"], seeded["cred_id"])["status"] == "dead"

    # Probe (/v1/models) returns 200 -> auto-reactivate
    t_resp = app_client.post(f"/api/keys/{seeded['cred_id']}/test", json={})
    assert t_resp.status_code == 200, t_resp.text
    tj = t_resp.json()
    assert tj["ok"] is True
    assert tj.get("reactivated") is True, tj

    cred = _get_key_from_catalog(app_client, seeded["leg_id"], seeded["cred_id"])
    assert cred["status"] == "active"
    assert (cred.get("last_error") or "") == ""
    assert float(cred.get("cooldown_until") or 0.0) <= 0.0

    mock_upstream.clear()
    r_px = send_chat_proxy_http(app_client, seeded["client_token"])
    assert r_px.status_code == 200, r_px.text
    assert mock_upstream.last_request("openai").org_key == "sk-react-1111"


def test_v048_t1_e3_post_key_test_200_on_already_active_key_reports_reactivated_false(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="E3ActiveTest", template_name="E3ActiveTestTpl")
    t_resp = app_client.post(f"/api/keys/{seeded['cred_id']}/test", json={})
    assert t_resp.status_code == 200, t_resp.text
    tj = t_resp.json()
    assert tj["ok"] is True
    assert tj.get("reactivated") is False
    assert _get_key_from_catalog(app_client, seeded["leg_id"], seeded["cred_id"])["status"] == "active"


def test_v048_t1_e3_cli_key_update_status_active_and_disabled_parity(app_client, isolated_env, run_nhctl, mock_upstream) -> None:
    chain = _seed_multi_leg_chain(app_client, mock_upstream, prefix="E3Cli", leg1_keys=("sk-cli-k1", "sk-cli-k2"))
    k1_id = chain["k1_ids"][0]

    # Disable via CLI
    c_dis, p_dis, o_dis, e_dis = run_nhctl(["key", "update", k1_id, "--status", "disabled", "--json"])
    assert_cli_envelope(c_dis, p_dis, o_dis, e_dis)
    reload_app_snapshot(app_client, isolated_env)
    assert _get_key_from_catalog(app_client, chain["l1"], k1_id)["status"] == "disabled"

    assert send_chat_proxy_http(app_client, chain["client_token"]).status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-cli-k2"

    # Reactivate via CLI
    c_act, p_act, o_act, e_act = run_nhctl(["key", "update", k1_id, "--status", "active", "--json"])
    assert_cli_envelope(c_act, p_act, o_act, e_act)
    reload_app_snapshot(app_client, isolated_env)
    k1_after = _get_key_from_catalog(app_client, chain["l1"], k1_id)
    assert k1_after["status"] == "active"
    assert (k1_after.get("last_error") or "") == ""

    mock_upstream.clear()
    assert send_chat_proxy_http(app_client, chain["client_token"]).status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-cli-k1"
