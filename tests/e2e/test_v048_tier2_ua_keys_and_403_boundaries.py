"""Tier 2 Opaque-Box E2E Boundary & Error Tests (v0.4.8): UA Policy, 403 client_not_allowed & Keys.

Covers:
- E1: Provider UA & Custom Header Boundaries / Validation / Security Hygiene (6 tests)
- E2: `403 client_not_allowed` Edge Cases, SSE Streaming & Misclassification Guards (5 tests)
- E3: Key Reactivation & `disabled` Status Boundaries, RBAC & 404/400 Error Paths (6 tests)
"""
from __future__ import annotations

from typing import Any

from tests.e2e.conftest import (
    assert_cli_envelope,
    collect_sse_text,
    commit_routing_ops_http,
    extract_id,
    seed_client_http,
    seed_key_http,
    seed_leg_http,
    seed_provider_http,
    seed_proxy_route_http,
    send_chat_proxy_http,
)


def _get_provider_extra(client: Any, provider_id: str) -> dict[str, Any]:
    cat = client.get("/api/routing/catalog")
    assert cat.status_code == 200, cat.text
    prov = next(p for p in cat.json()["providers"] if p["id"] == provider_id)
    return dict(prov.get("extra") or {})


def _get_key_from_catalog(client: Any, leg_id: str, cred_id: str) -> dict[str, Any]:
    cat = client.get("/api/routing/catalog")
    assert cat.status_code == 200, cat.text
    leg = next(lg for lg in cat.json()["legs"] if lg["id"] == leg_id)
    return next(c for c in leg["credentials"] if c["id"] == cred_id)


def _seed_2leg(
    app_client: Any, mock_upstream: Any, *, prefix: str,
    p1_extra: dict[str, Any] | None = None, leg1_error_script: Any = None,
) -> dict[str, Any]:
    p1 = extract_id(seed_provider_http(app_client, name=f"{prefix}-P1", prefix="A", base_url=mock_upstream.base_url, **(p1_extra or {})), "provider")
    p2 = extract_id(seed_provider_http(app_client, name=f"{prefix}-P2", prefix="B", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id=f"{prefix}-L1", model_id="gpt-5"), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p2, leg_id=f"{prefix}-L2", model_id="gpt-5-mini"), "leg")
    k1 = extract_id(seed_key_http(app_client, leg_id=l1, secret=f"sk-{prefix.lower()}-k1", label="K1", sort_order=1), "credential", "key")
    k1b = extract_id(seed_key_http(app_client, leg_id=l1, secret=f"sk-{prefix.lower()}-k1b", label="K1b", sort_order=2), "credential", "key")
    k2 = extract_id(seed_key_http(app_client, leg_id=l2, secret=f"sk-{prefix.lower()}-k2", label="K2"), "credential", "key")
    tid = f"tpl-{prefix.lower()}"
    ops = [
        ("create_template", {"id": tid, "name": prefix}),
        ("add_leg", {"template_id": tid, "leg_id": l1}),
        ("add_leg", {"template_id": tid, "leg_id": l2}),
    ]
    if leg1_error_script is not None:
        ops.append(("set_error_script", {"leg_id": l1, "preset": "custom", "rules": leg1_error_script}))
    commit_routing_ops_http(app_client, ops=ops)
    cli = seed_client_http(app_client, name=f"{prefix}Cli", text_tool_template=tid)
    return {"p1": p1, "p2": p2, "l1": l1, "l2": l2, "k1": k1, "k1b": k1b, "k2": k2, "tid": tid, "token": cli["token"]}


# ===========================================================================
# E1 — Provider UA & Headers Boundaries (6 tests)
# ===========================================================================


def test_v048_t2_e1_invalid_ua_mode_rejected_400_and_cli_exit2(app_client, run_nhctl, mock_upstream) -> None:
    r_post = app_client.post(
        "/api/providers",
        json={"name": "BadUaPost", "prefix": "B", "base_url": mock_upstream.base_url, "protocol": "openai", "ua_mode": "bogus"},
    )
    assert r_post.status_code in (400, 422), r_post.text

    prov = seed_provider_http(app_client, name="GoodUaProv", prefix="G", base_url=mock_upstream.base_url, ua_mode="passthrough")
    pid = extract_id(prov, "provider")
    r_patch = app_client.patch(f"/api/providers/{pid}", json={"ua_mode": "strict_magic"})
    assert r_patch.status_code in (400, 422), r_patch.text
    assert _get_provider_extra(app_client, pid).get("ua_mode", "passthrough") == "passthrough"

    c_add, p_add, o_add, e_add = run_nhctl(
        [
            "provider", "add", "--id", "bad-ua-cli", "--name", "BadCli", "--prefix", "X",
            "--base-url", mock_upstream.base_url, "--protocol", "openai", "--ua-mode", "bogus", "--json",
        ]
    )
    assert_cli_envelope(c_add, p_add, o_add, e_add, expected_ok=False, expected_exit=2)

    c_upd, p_upd, o_upd, e_upd = run_nhctl(["provider", "update", pid, "--ua-mode", "bogus", "--json"])
    assert_cli_envelope(c_upd, p_upd, o_upd, e_upd, expected_ok=False, expected_exit=2)


def test_v048_t2_e1_fallback_all_10_raw_sdk_ua_substrings_case_insensitive(app_client, mock_upstream) -> None:
    prov = seed_provider_http(
        app_client,
        name="All10SdkProv",
        prefix="S",
        base_url=mock_upstream.base_url,
        extra={"ua_mode": "fallback", "user_agent": "CodingFallback/9.9"},
    )
    pid = extract_id(prov, "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")
    seed_key_http(app_client, leg_id=lid, secret="sk-all10-sdk-1")
    commit_routing_ops_http(
        app_client,
        ops=[("create_template", {"id": "tpl-t2-sdk", "name": "Sdk10"}), ("add_leg", {"template_id": "tpl-t2-sdk", "leg_id": lid})],
    )
    cli = seed_client_http(app_client, name="Sdk10Cli", text_tool_template="tpl-t2-sdk")

    raw_uas = (
        "Python-HTTPX/0.27.0",
        "OpenAI/Python 1.52.0",
        "openai-python/1.40",
        "python-requests/2.32.3",
        "CURL/8.5.0",
        "Axios/1.7.2",
        "node-fetch/3.3.2",
        "Go-http-client/2.0",
        "Undici/6.19.0",
        "aiohttp/3.9.5",
    )
    for raw_ua in raw_uas:
        mock_upstream.clear()
        r = send_chat_proxy_http(app_client, cli["token"], user_agent=raw_ua)
        assert r.status_code == 200, r.text
        got_ua = mock_upstream.last_request("openai").headers_lower.get("user-agent")
        assert got_ua == "CodingFallback/9.9", f"Raw SDK UA {raw_ua!r} was not replaced: got {got_ua!r}"

    # Coding clients must be preserved
    for coding_ua in ("Cursor/0.48.0", "ClaudeCode/1.5", "codex_cli_rs/0.39.0"):
        mock_upstream.clear()
        r = send_chat_proxy_http(app_client, cli["token"], user_agent=coding_ua)
        assert r.status_code == 200, r.text
        assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == coding_ua


def test_v048_t2_e1_override_mode_blank_ua_and_non_dict_extra_headers_rejected(app_client, mock_upstream) -> None:
    # Non-dict extra_headers rejected
    r_bad_hdr = app_client.post(
        "/api/providers",
        json={"name": "BadHdrType", "prefix": "B", "base_url": mock_upstream.base_url, "protocol": "openai", "extra_headers": ["not-a-dict"]},
    )
    assert r_bad_hdr.status_code in (400, 422), r_bad_hdr.text

    # Override mode with blank user_agent either rejected (400/422) or falls back safely without sending empty UA
    r_blank = app_client.post(
        "/api/providers",
        json={"name": "BlankOvr", "prefix": "K", "base_url": mock_upstream.base_url, "protocol": "openai", "ua_mode": "override", "user_agent": "   "},
    )
    if r_blank.status_code in (200, 201):
        pid = extract_id(r_blank.json(), "provider")
        lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")
        seed_key_http(app_client, leg_id=lid, secret="sk-blank-ua")
        commit_routing_ops_http(app_client, ops=[("create_template", {"id": "tpl-blank-ua", "name": "Blank"}), ("add_leg", {"template_id": "tpl-blank-ua", "leg_id": lid})])
        cli = seed_client_http(app_client, name="BlankCli", text_tool_template="tpl-blank-ua")
        r_px = send_chat_proxy_http(app_client, cli["token"], user_agent="SafeFallback/1.0")
        assert r_px.status_code == 200
        assert mock_upstream.last_request("openai").headers_lower.get("user-agent", "").strip() != ""
    else:
        assert r_blank.status_code in (400, 422)


def test_v048_t2_e1_provider_extra_headers_strip_auth_and_hop_by_hop_headers(app_client, mock_upstream) -> None:
    prov = seed_provider_http(
        app_client,
        name="StripHdrProv",
        prefix="T",
        base_url=mock_upstream.base_url,
        extra={
            "ua_mode": "override",
            "user_agent": "SafeUA/1.0",
            "extra_headers": {
                "Authorization": "Bearer rogue-token",
                "x-api-key": "rogue-ant",
                "x-goog-api-key": "rogue-goog",
                "Host": "evil.example.com",
                "Connection": "close",
                "Transfer-Encoding": "chunked",
                "X-Ok-Custom": "allowed",
            },
        },
    )
    pid = extract_id(prov, "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")
    seed_key_http(app_client, leg_id=lid, secret="sk-real-strip-9999")
    commit_routing_ops_http(
        app_client,
        ops=[("create_template", {"id": "tpl-strip-hdr", "name": "StripHdr"}), ("add_leg", {"template_id": "tpl-strip-hdr", "leg_id": lid})],
    )
    cli = seed_client_http(app_client, name="StripHdrCli", text_tool_template="tpl-strip-hdr")

    # 1. Proxy call
    assert send_chat_proxy_http(app_client, cli["token"]).status_code == 200
    px = mock_upstream.last_request("openai")
    assert px.headers_lower.get("authorization") == "Bearer sk-real-strip-9999"
    assert "x-api-key" not in px.headers_lower
    assert "x-goog-api-key" not in px.headers_lower
    assert "transfer-encoding" not in px.headers_lower
    assert px.headers_lower.get("connection") != "close"
    assert px.headers_lower.get("host") != "evil.example.com"
    assert px.headers_lower.get("x-ok-custom") == "allowed"

    # 2. Probe call
    mock_upstream.clear()
    assert app_client.post(f"/api/providers/{pid}/probe", json={}).status_code == 200
    pr = mock_upstream.last_request("models")
    assert pr.headers_lower.get("authorization") == "Bearer sk-real-strip-9999"
    assert "x-api-key" not in pr.headers_lower
    assert "x-goog-api-key" not in pr.headers_lower
    assert "transfer-encoding" not in pr.headers_lower
    assert pr.headers_lower.get("connection") != "close"
    assert pr.headers_lower.get("x-ok-custom") == "allowed"
    assert pr.headers_lower.get("host") != "evil.example.com"


def test_v048_t2_e1_custom_headers_crlf_injection_and_bad_json_rejected(app_client, run_nhctl, mock_upstream) -> None:
    r_crlf_ua = app_client.post(
        "/api/providers",
        json={"name": "CrlfUA", "prefix": "R", "base_url": mock_upstream.base_url, "protocol": "openai", "ua_mode": "override", "user_agent": "Evil\r\nX-Injected: 1"},
    )
    assert r_crlf_ua.status_code in (400, 422), r_crlf_ua.text

    r_crlf_hdr = app_client.post(
        "/api/providers",
        json={"name": "CrlfHdr", "prefix": "R", "base_url": mock_upstream.base_url, "protocol": "openai", "extra_headers": {"X-Bad": "val\r\nInjected: yes"}},
    )
    assert r_crlf_hdr.status_code in (400, 422), r_crlf_hdr.text

    c_bad_json, p_bad, o_bad, e_bad = run_nhctl(
        [
            "provider", "add", "--id", "bad-json-hdr", "--name", "BadJsonHdr", "--prefix", "J",
            "--base-url", mock_upstream.base_url, "--protocol", "openai", "--headers-json", "{broken-json", "--json",
        ]
    )
    assert_cli_envelope(c_bad_json, p_bad, o_bad, e_bad, expected_ok=False, expected_exit=2)


def test_provider_ua_clear_from_form_keeps_override_and_forwards_client(app_client, mock_upstream) -> None:
    prov = seed_provider_http(
        app_client, name="ClearUA", prefix="CU", base_url=mock_upstream.base_url,
        extra={"ua_mode": "override", "user_agent": "Old/1", "extra_headers": {"X-Old": "old"}, "issuer_scope": "keep"},
    )
    pid = extract_id(prov, "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")
    seed_key_http(app_client, leg_id=lid, secret="sk-test-clear")
    commit_routing_ops_http(app_client, ops=[
        ("create_template", {"id": "tpl-clear", "name": "ClearUA"}),
        ("add_leg", {"template_id": "tpl-clear", "leg_id": lid}),
    ])
    cli = seed_client_http(app_client, name="ClearCli", text_tool_template="tpl-clear")
    response = app_client.patch(f"/api/providers/{pid}", json={
        "extra": {"ua_mode": "override", "user_agent": None, "extra_headers": {}},
    })
    assert response.status_code == 200, response.text
    assert _get_provider_extra(app_client, pid) == {"ua_mode": "override", "issuer_scope": "keep"}
    assert send_chat_proxy_http(app_client, cli["token"], user_agent="Client/1").status_code == 200
    headers = mock_upstream.last_request("openai").headers_lower
    assert headers["user-agent"] == "Client/1"
    assert "x-old" not in headers


def test_v048_t2_e1_top_level_ua_patch_preserves_extra_keys_and_updates_live_snapshot(app_client, mock_upstream) -> None:
    prov = seed_provider_http(
        app_client,
        name="LivePatchProv",
        prefix="L",
        base_url=mock_upstream.base_url,
        extra={"issuer_scope": "keep-scope", "ua_mode": "override", "user_agent": "InitialUA/1.0"},
    )
    pid = extract_id(prov, "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")
    seed_key_http(app_client, leg_id=lid, secret="sk-live-patch-1")
    commit_routing_ops_http(app_client, ops=[("create_template", {"id": "tpl-live-patch", "name": "LivePatch"}), ("add_leg", {"template_id": "tpl-live-patch", "leg_id": lid})])
    cli = seed_client_http(app_client, name="LivePatchCli", text_tool_template="tpl-live-patch")

    assert send_chat_proxy_http(app_client, cli["token"], user_agent="Cursor/1.0").status_code == 200
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "InitialUA/1.0"

    # Switch to passthrough and clear user_agent; unrelated `issuer_scope` must stay intact
    r_patch = app_client.patch(f"/api/providers/{pid}", json={"ua_mode": "passthrough", "user_agent": ""})
    assert r_patch.status_code == 200, r_patch.text
    extra = _get_provider_extra(app_client, pid)
    assert extra.get("issuer_scope") == "keep-scope"
    assert extra.get("ua_mode") == "passthrough"

    mock_upstream.clear()
    assert send_chat_proxy_http(app_client, cli["token"], user_agent="Cursor/1.0").status_code == 200
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "Cursor/1.0"


# ===========================================================================
# E2 — `403 client_not_allowed` Boundaries (5 tests)
# ===========================================================================


def test_v048_t2_e2_403_client_not_allowed_plain_text_body_handled(app_client, mock_upstream) -> None:
    chain = _seed_2leg(
        app_client, mock_upstream, prefix="E2Plain",
        leg1_error_script={"4xx": [{"action": "next_leg"}]},
    )
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 403, "raw_body": "Forbidden: client_not_allowed for this gateway"},
            {"text": "leg2-after-plain-403"},
        ],
    )

    resp = send_chat_proxy_http(app_client, chain["token"])
    assert resp.status_code == 200, resp.text
    assert [r.org_key for r in mock_upstream.requests] == ["sk-e2plain-k1", "sk-e2plain-k2"]
    assert _get_key_from_catalog(app_client, chain["l1"], chain["k1"])["status"] == "active"
    assert _get_key_from_catalog(app_client, chain["l1"], chain["k1b"])["status"] == "active"


def test_v048_t2_e2_403_client_not_allowed_sse_stream_pre_byte_failover(app_client, mock_upstream) -> None:
    chain = _seed_2leg(
        app_client, mock_upstream, prefix="E2Sse",
        leg1_error_script={"4xx": [{"action": "next_leg"}]},
    )
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 403, "json_body": {"error": {"code": "client_not_allowed", "message": "client_not_allowed"}}},
            {"text": "stream-ok-from-leg2"},
        ],
    )

    with app_client.stream(
        "POST",
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {chain['token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": True},
    ) as r:
        assert r.status_code == 200
        raw = "".join(r.iter_text())

    assert "stream-ok-from-leg2" in collect_sse_text(raw)
    assert "data: [DONE]" in raw
    assert [req.org_key for req in mock_upstream.requests] == ["sk-e2sse-k1", "sk-e2sse-k2"]
    assert _get_key_from_catalog(app_client, chain["l1"], chain["k1"])["status"] == "active"


def test_v048_t2_e2_403_client_not_allowed_text_on_401_or_500_not_misclassified(app_client, mock_upstream) -> None:
    # 1. HTTP 401 containing "client_not_allowed" is still a 401 credential failure (marks key dead)
    c401 = _seed_2leg(app_client, mock_upstream, prefix="E2Not401")
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 401, "json_body": {"error": {"message": "client_not_allowed in 401 body"}}},
            {"text": "k1b-ok"},
        ],
    )
    r1 = send_chat_proxy_http(app_client, c401["token"])
    assert r1.status_code == 200, r1.text
    assert _get_key_from_catalog(app_client, c401["l1"], c401["k1"])["status"] == "dead"

    # 2. HTTP 500 containing "client_not_allowed" follows 5xx script without killing key or skipping 5xx semantics
    c500 = _seed_2leg(app_client, mock_upstream, prefix="E2Not500")
    mock_upstream.clear()
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 500, "json_body": {"error": {"message": "client_not_allowed transient 500"}}},
            {"text": "recovered-500"},
        ],
    )
    r2 = send_chat_proxy_http(app_client, c500["token"])
    assert r2.status_code == 200, r2.text
    assert [r.org_key for r in mock_upstream.requests] == ["sk-e2not500-k1", "sk-e2not500-k1"]
    assert _get_key_from_catalog(app_client, c500["l1"], c500["k1"])["status"] == "active"


def test_v048_t2_e2_403_client_not_allowed_logs_preserve_attempt_error_without_dead_key(app_client, mock_upstream) -> None:
    chain = _seed_2leg(
        app_client, mock_upstream, prefix="E2Log",
        leg1_error_script={"4xx": [{"action": "next_leg"}]},
    )
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 403, "json_body": {"error": {"code": "client_not_allowed", "message": "UA blocked"}}},
            {"text": "leg2-ok"},
        ],
    )

    assert send_chat_proxy_http(app_client, chain["token"]).status_code == 200
    items = app_client.get("/api/logs/requests?page=1&page_size=10").json()["items"]
    req_item = items[0]
    assert req_item["outcome_category"] == "recovered"
    detail = app_client.get(f"/api/logs/requests/{req_item['request_id']}").json()
    assert detail["attempts"][0]["status_code"] == 403
    assert detail["attempts"][1]["status_code"] == 200
    assert _get_key_from_catalog(app_client, chain["l1"], chain["k1"])["status"] == "active"


def test_v048_t2_e2_403_client_not_allowed_leaves_leg1_ready_after_ua_fix(app_client, mock_upstream) -> None:
    chain = _seed_2leg(
        app_client, mock_upstream, prefix="E2Ready", p1_extra={"ua_mode": "passthrough"},
        leg1_error_script={"4xx": [{"action": "next_leg"}]},
    )
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 403, "json_body": {"error": {"code": "client_not_allowed", "message": "client_not_allowed"}}},
            {"text": "leg2-temp"},
        ],
    )
    assert send_chat_proxy_http(app_client, chain["token"], user_agent="python-httpx/0.27").status_code == 200
    assert _get_key_from_catalog(app_client, chain["l1"], chain["k1"])["status"] == "active"

    # Fix UA on Provider 1 without needing to touch/reactivate keys -> Leg 1 immediately serves next call
    assert app_client.patch(f"/api/providers/{chain['p1']}", json={"ua_mode": "override", "user_agent": "HermesAgent/1.0"}).status_code == 200
    mock_upstream.clear()
    mock_upstream.enqueue("openai", {"text": "leg1-resumed"})
    r2 = send_chat_proxy_http(app_client, chain["token"], user_agent="python-httpx/0.27")
    assert r2.status_code == 200, r2.text
    req = mock_upstream.last_request("openai")
    assert req.org_key == "sk-e2ready-k1"
    assert req.headers_lower.get("user-agent") == "HermesAgent/1.0"


# ===========================================================================
# E3 — Key Reactivation & `disabled` Status Boundaries (6 tests)
# ===========================================================================


def test_v048_t2_e3_patch_key_invalid_status_dead_or_cooldown_rejected(app_client, run_nhctl, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="E3InvStCli", template_name="E3InvStTpl")
    kid = seeded["cred_id"]

    for bad_status in ("dead", "cooldown", "reauth_required", "bogus_status"):
        r = app_client.patch(f"/api/keys/{kid}", json={"status": bad_status})
        assert r.status_code in (400, 422), f"PATCH key status={bad_status!r} must be rejected: {r.status_code} {r.text}"

    c_bad, p_bad, o_bad, e_bad = run_nhctl(["key", "update", kid, "--status", "dead", "--json"])
    assert_cli_envelope(c_bad, p_bad, o_bad, e_bad, expected_ok=False, expected_exit=2)
    assert _get_key_from_catalog(app_client, seeded["leg_id"], kid)["status"] == "active"


def test_v048_t2_e3_post_key_test_non_200_preserves_dead_status_and_error(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="E3FailTestCli", template_name="E3FailTestTpl")
    mock_upstream.enqueue("openai", {"status_code": 401, "json_body": {"error": {"message": "Original auth failure"}}})
    assert send_chat_proxy_http(app_client, seeded["client_token"]).status_code >= 400
    assert _get_key_from_catalog(app_client, seeded["leg_id"], seeded["cred_id"])["status"] == "dead"

    # Key test fails with upstream 401 -> remains dead with last_error intact
    mock_upstream.enqueue("models", {"status_code": 401, "json_body": {"error": {"message": "Still unauthorized"}}})
    t_resp = app_client.post(f"/api/keys/{seeded['cred_id']}/test", json={})
    if t_resp.status_code == 200:
        assert t_resp.json()["ok"] is False
        assert t_resp.json().get("reactivated") is not True
    else:
        assert t_resp.status_code >= 400

    cred = _get_key_from_catalog(app_client, seeded["leg_id"], seeded["cred_id"])
    assert cred["status"] == "dead"
    assert cred.get("last_error")


def test_v048_t2_e3_post_key_test_200_reactivates_cooldown_key(app_client, mock_upstream) -> None:
    chain = _seed_2leg(app_client, mock_upstream, prefix="E3CoolTest")
    # Put K1 into cooldown via 429
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    op_resp = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_error_script", "args": {"leg_id": chain["l1"], "preset": "custom", "rules": [{"on": "429", "action": "cooldown_key", "seconds": 120, "then": ["next_key", "next_leg"]}]}},
    )
    assert op_resp.status_code == 200, op_resp.text
    op = op_resp.json()
    com_resp = app_client.post(f"/api/routing/drafts/{did}/commit", json={"base_version": ver, "draft_revision": op["draft_revision"], "summary": "cd"})
    assert com_resp.status_code == 200, com_resp.text

    mock_upstream.script_responses("openai", [{"status_code": 429}, {"text": "k1b-ok"}])
    assert send_chat_proxy_http(app_client, chain["token"]).status_code == 200
    assert _get_key_from_catalog(app_client, chain["l1"], chain["k1"])["status"] == "cooldown"

    t_resp = app_client.post(f"/api/keys/{chain['k1']}/test", json={})
    assert t_resp.status_code == 200, t_resp.text
    assert t_resp.json()["ok"] is True
    assert t_resp.json().get("reactivated") is True

    cred = _get_key_from_catalog(app_client, chain["l1"], chain["k1"])
    assert cred["status"] == "active"
    assert (cred.get("last_error") or "") == ""
    assert float(cred.get("cooldown_until") or 0.0) <= 0.0


def test_v048_t2_e3_all_keys_disabled_skips_leg_or_returns_503_gate_blocked(app_client, mock_upstream) -> None:
    # 1. Single-leg route with disabled sole key -> 503 with 0 upstream calls
    s1 = seed_proxy_route_http(app_client, mock_upstream, client_name="E3AllDis1Cli", template_name="E3AllDis1Tpl")
    assert app_client.patch(f"/api/keys/{s1['cred_id']}", json={"status": "disabled"}).status_code == 200
    r_blk = send_chat_proxy_http(app_client, s1["client_token"])
    assert r_blk.status_code == 503, r_blk.text
    assert len(mock_upstream.requests) == 0

    # 2. Two-leg route with all Leg 1 keys disabled -> skips Leg 1 and hits Leg 2 (200)
    c2 = _seed_2leg(app_client, mock_upstream, prefix="E3AllDis2")
    assert app_client.patch(f"/api/keys/{c2['k1']}", json={"status": "disabled"}).status_code == 200
    assert app_client.patch(f"/api/keys/{c2['k1b']}", json={"status": "disabled"}).status_code == 200
    r_ok = send_chat_proxy_http(app_client, c2["token"])
    assert r_ok.status_code == 200, r_ok.text
    assert len(mock_upstream.requests) == 1
    assert mock_upstream.requests[0].org_key == "sk-e3alldis2-k2"


def test_v048_t2_e3_patch_and_test_nonexistent_key_returns_404_and_cli_exit3(app_client, run_nhctl) -> None:
    r_patch = app_client.patch("/api/keys/cred-missing-9999", json={"status": "active"})
    assert r_patch.status_code == 404, r_patch.text

    r_test = app_client.post("/api/keys/cred-missing-9999/test", json={})
    assert r_test.status_code == 404, r_test.text

    c, p, o, e = run_nhctl(["key", "update", "cred-missing-9999", "--status", "active", "--json"])
    assert_cli_envelope(c, p, o, e, expected_ok=False, expected_exit=3)


def test_v048_t2_e3_cli_key_update_empty_flags_exit2_and_rbac_exit5(app_client, run_nhctl, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="E3RbacCli", template_name="E3RbacTpl")
    kid = seeded["cred_id"]

    # Empty flags -> validation failure (exit 2)
    c_empty, p_empty, o_empty, e_empty = run_nhctl(["key", "update", kid, "--json"])
    assert_cli_envelope(c_empty, p_empty, o_empty, e_empty, expected_ok=False, expected_exit=2)

    # Unauthorized principals (`internal_assistant`, `external_agent`) -> RBAC exit 5
    for principal in ("internal_assistant", "external_agent"):
        c_rbac, p_rbac, o_rbac, e_rbac = run_nhctl(
            ["key", "update", kid, "--status", "disabled", "--json"],
            env_overrides={"NH_CLI_DEFAULT_PRINCIPAL": principal},
        )
        assert_cli_envelope(c_rbac, p_rbac, o_rbac, e_rbac, expected_ok=False, expected_exit=5)
