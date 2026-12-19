"""Tier 3 Opaque-Box E2E Tests (v0.4.8): Cross-Feature Pairwise Combinations (E1-E7).

Covers 8 pairwise combinations across:
- T3-1: Provider fallback UA + Chain hooks + Composable sub-chains (E1 + E4 + E6)
- T3-2: 403 client_not_allowed + Per-leg error_script turn_limit failover/stop (E2 + E5)
- T3-3: Key reactivation (dead -> active) + Session-scoped turn limits (E3 + E7)
- T3-4: Nested sub-chain carries hook context into downstream legs & Simulator (E4 + E6)
- T3-5: Override UA + Disabled key + Per-leg turn_limit stop 400 (E1 + E3 + E5)
- T3-6: CLI hook/subchain/simulate + Dual-Mode SSE routing_committed + Live proxy (E1 + E4 + E6 + E7)
- T3-7: Probe & key test auto-reactivation + Provider extra_headers hygiene (E1 + E3)
- T3-8: Strict ceiling validation + turn vs session scope (E5 + E7)
"""
from __future__ import annotations

from typing import Any

import httpx

from tests.e2e.conftest import (
    assert_cli_envelope,
    commit_routing_ops_http,
    extract_id,
    reload_app_snapshot,
    seed_client_http,
    seed_key_http,
    seed_leg_http,
    seed_provider_http,
    send_chat_proxy_http,
)


def _get_key_from_catalog(client: Any, leg_id: str, cred_id: str) -> dict[str, Any]:
    cat = client.get("/api/routing/catalog")
    assert cat.status_code == 200, cat.text
    leg = next(lg for lg in cat.json()["legs"] if lg["id"] == leg_id)
    return next(c for c in leg["credentials"] if c["id"] == cred_id)


# ===========================================================================
# T3-1: Provider Fallback UA + Chain Hooks + Composable Sub-Chain (E1+E4+E6)
# ===========================================================================


def test_v048_t3_hook_subchain_and_provider_fallback_ua(app_client, mock_upstream) -> None:
    p1 = extract_id(
        seed_provider_http(
            app_client,
            name="T3-1-P1",
            prefix="A",
            base_url=mock_upstream.base_url,
            extra={"ua_mode": "fallback", "user_agent": "ProviderFallbackAgent/1.0", "extra_headers": {"X-Prov": "p1"}},
        ),
        "provider",
    )
    l_pre = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="T3-Pre", model_id="gpt-5"), "leg")
    l_sub = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="T3-Sub", model_id="gpt-5-mini"), "leg")
    l_post = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="T3-Post", model_id="gpt-5-nano"), "leg")
    seed_key_http(app_client, leg_id=l_pre, secret="sk-t31-pre")
    seed_key_http(app_client, leg_id=l_sub, secret="sk-t31-sub")
    seed_key_http(app_client, leg_id=l_post, secret="sk-t31-post")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-t31-sub", "name": "T31Sub"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-t31-sub",
                    "attr": "items",
                    "value": [
                        {"type": "hook", "hook_type": "set_headers", "id": "hk-sub", "headers": {"X-Sub": "s1", "X-Prov": "sub-override"}},
                        {"type": "leg", "leg_id": l_sub},
                    ],
                },
            ),
            ("create_template", {"id": "tpl-t31-main", "name": "T31Main"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-t31-main",
                    "attr": "items",
                    "value": [
                        {"type": "leg", "leg_id": l_pre},
                        {"type": "template", "template_id": "tpl-t31-sub"},
                        {"type": "hook", "hook_type": "override_ua", "id": "hk-main", "ua_mode": "override", "user_agent": "HookAgent/2.0"},
                        {"type": "leg", "leg_id": l_post},
                    ],
                },
            ),
            ("set_error_script", {"leg_id": l_pre, "preset": "custom", "rules": [{"on": "5xx", "action": "next_leg"}]}),
            ("set_error_script", {"leg_id": l_sub, "preset": "custom", "rules": [{"on": "5xx", "action": "next_leg"}]}),
        ],
    )
    cli = seed_client_http(app_client, name="T31Cli", text_tool_template="tpl-t31-main")

    # 1. Raw SDK UA fails over Pre(500) -> Sub(500) -> Post(200)
    mock_upstream.script_responses("openai", [{"status_code": 500}, {"status_code": 500}, {"text": "post-ok"}])
    r1 = send_chat_proxy_http(app_client, cli["token"], user_agent="python-httpx/0.27.0")
    assert r1.status_code == 200, r1.text
    assert len(mock_upstream.requests) == 3

    req_pre, req_sub, req_post = mock_upstream.requests
    assert req_pre.headers_lower.get("user-agent") == "ProviderFallbackAgent/1.0"
    assert req_pre.headers_lower.get("x-prov") == "p1"

    assert req_sub.headers_lower.get("user-agent") == "ProviderFallbackAgent/1.0"
    assert req_sub.headers_lower.get("x-prov") == "sub-override"
    assert req_sub.headers_lower.get("x-sub") == "s1"

    assert req_post.headers_lower.get("user-agent") == "HookAgent/2.0"
    assert req_post.headers_lower.get("x-prov") == "sub-override"
    assert req_post.headers_lower.get("x-sub") == "s1"

    # 2. Coding-client UA preserved by fallback mode on L-Pre
    mock_upstream.clear()
    mock_upstream.enqueue("openai", {"text": "pre-coding-ok"})
    r2 = send_chat_proxy_http(app_client, cli["token"], user_agent="ClaudeCode/1.2")
    assert r2.status_code == 200, r2.text
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "ClaudeCode/1.2"


# ===========================================================================
# T3-2: 403 client_not_allowed + Per-Leg turn_limit stop (E2 + E5)
# ===========================================================================


def test_v048_t3_403_client_not_allowed_and_per_leg_turn_limit_failover(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="T32-P1", prefix="A", base_url=mock_upstream.base_url), "provider")
    p2 = extract_id(seed_provider_http(app_client, name="T32-P2", prefix="B", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="T32-L1", model_id="gpt-5"), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p2, leg_id="T32-L2", model_id="gpt-5-mini", max_requests_per_turn=3), "leg")
    k1a = extract_id(seed_key_http(app_client, leg_id=l1, secret="sk-t32-k1a", label="K1a", sort_order=1), "credential", "key")
    k1b = extract_id(seed_key_http(app_client, leg_id=l1, secret="sk-t32-k1b", label="K1b", sort_order=2), "credential", "key")
    seed_key_http(app_client, leg_id=l2, secret="sk-t32-k2", label="K2")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-t32", "name": "T32"}),
            ("add_leg", {"template_id": "tpl-t32", "leg_id": l1}),
            ("add_leg", {"template_id": "tpl-t32", "leg_id": l2}),
            ("set_error_script", {"leg_id": l1, "preset": "custom", "rules": {
                "4xx": [{"action": "next_leg"}], "turn_limit": [{"action": "next_leg"}],
            }}),
            ("set_error_script", {"leg_id": l2, "preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}),
        ],
    )
    cli = seed_client_http(app_client, name="T32Cli", text_tool_template="tpl-t32")

    def _spec(req):
        if req.org_key.startswith("sk-t32-k1"):
            return {"status_code": 403, "json_body": {"error": {"code": "client_not_allowed", "message": "client_not_allowed"}}}
        return {"text": "l2-ok"}

    mock_upstream.script_responses("openai", [_spec, _spec, _spec])

    # Req 1: L1 hits 403 client_not_allowed -> jumps straight to L2 (K1b NOT burned) -> 200 (L2 count=1/1)
    r1 = send_chat_proxy_http(app_client, cli["token"], session_id="s-t32", turn_id="t-1")
    assert r1.status_code == 200, r1.text
    assert [r.org_key for r in mock_upstream.requests] == ["sk-t32-k1a", "sk-t32-k2"]
    assert _get_key_from_catalog(app_client, l1, k1a)["status"] == "active"
    assert _get_key_from_catalog(app_client, l1, k1b)["status"] == "active"

    # Req 2 same turn: L1 hits 403 client_not_allowed -> L2 proactively hits turn_limit stop -> HTTP 400 (0 calls to L2)
    mock_upstream.clear()
    mock_upstream.enqueue("openai", _spec)
    r2 = send_chat_proxy_http(app_client, cli["token"], session_id="s-t32", turn_id="t-1")
    assert r2.status_code == 400, r2.text
    assert [r.org_key for r in mock_upstream.requests] == ["sk-t32-k1a"]


# ===========================================================================
# T3-3: Reactivated Key + Session-Scoped Turn Limit (E3 + E7)
# ===========================================================================


def test_v048_t3_reactivated_key_and_session_scoped_turn_limit(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="T33-P1", prefix="A", base_url=mock_upstream.base_url, max_requests_per_turn=4, turn_limit_scope="session"), "provider")
    p2 = extract_id(seed_provider_http(app_client, name="T33-P2", prefix="B", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="T33-L1", model_id="gpt-5"), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p2, leg_id="T33-L2", model_id="gpt-5-mini"), "leg")
    k1 = extract_id(seed_key_http(app_client, leg_id=l1, secret="sk-t33-k1"), "credential", "key")
    seed_key_http(app_client, leg_id=l2, secret="sk-t33-k2")

    commit_routing_ops_http(
        app_client,
        ops=[("create_template", {"id": "tpl-t33", "name": "T33"}), ("add_leg", {"template_id": "tpl-t33", "leg_id": l1}), ("add_leg", {"template_id": "tpl-t33", "leg_id": l2})],
    )
    cli = seed_client_http(app_client, name="T33Cli", text_tool_template="tpl-t33")

    # Kill K1 via 401 -> reactivate via PATCH
    mock_upstream.script_responses("openai", [{"status_code": 401, "json_body": {"error": {"message": "Temp auth err"}}}, {"text": "bak"}])
    assert send_chat_proxy_http(app_client, cli["token"], session_id="sess-init", turn_id="t-0").status_code == 200
    assert _get_key_from_catalog(app_client, l1, k1)["status"] == "dead"

    assert app_client.patch(f"/api/keys/{k1}", json={"status": "active"}).status_code == 200
    k1_cat = _get_key_from_catalog(app_client, l1, k1)
    assert k1_cat["status"] == "active" and (k1_cat.get("last_error") or "") == "" and float(k1_cat.get("cooldown_until") or 0.0) <= 0.0

    # Session `sess-a`: 2 turns hit L1 (allow=2), 3rd turn fails over to L2
    mock_upstream.clear()
    for tid in ("t-1", "t-2"):
        assert send_chat_proxy_http(app_client, cli["token"], session_id="sess-a", turn_id=tid).status_code == 200
        assert mock_upstream.last_request("openai").org_key == "sk-t33-k1"

    assert send_chat_proxy_http(app_client, cli["token"], session_id="sess-a", turn_id="t-3").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-t33-k2"

    # Fresh session `sess-b`: routes back to reactivated K1 on L1
    assert send_chat_proxy_http(app_client, cli["token"], session_id="sess-b", turn_id="t-1").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-t33-k1"
    assert _get_key_from_catalog(app_client, l1, k1)["status"] == "active"


# ===========================================================================
# T3-4: Sub-Chain Carries Hook Context Into Downstream Legs (E4 + E6)
# ===========================================================================


def test_v048_t3_subchain_carries_hooks_into_downstream_legs(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="T34-P1", prefix="A", base_url=mock_upstream.base_url), "provider")
    l_sub = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="T34-Sub", model_id="gpt-5"), "leg")
    l_after = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="T34-After", model_id="gpt-5-mini"), "leg")
    seed_key_http(app_client, leg_id=l_sub, secret="sk-t34-sub")
    seed_key_http(app_client, leg_id=l_after, secret="sk-t34-after")

    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-t34-sub", "name": "T34Sub"}}).status_code == 200
    assert app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={
            "tool": "set_attribute",
            "args": {
                "template_id": "tpl-t34-sub",
                "attr": "items",
                "value": [
                    {"type": "hook", "hook_type": "override_ua", "id": "hk-in", "ua_mode": "override", "user_agent": "InnerAgent/1.0", "headers": {"X-Trace": "inner", "X-Inner": "1"}},
                    {"type": "leg", "leg_id": l_sub},
                ],
            },
        },
    ).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "set_error_script", "args": {"leg_id": l_sub, "preset": "custom", "rules": [{"on": "5xx", "action": "next_leg"}]}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-t34-par", "name": "T34Par"}}).status_code == 200
    op_resp = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={
            "tool": "set_attribute",
            "args": {
                "template_id": "tpl-t34-par",
                "attr": "items",
                "value": [
                    {"type": "hook", "hook_type": "set_headers", "id": "hk-out", "headers": {"X-Trace": "outer", "X-Outer": "1"}},
                    {"type": "template", "template_id": "tpl-t34-sub"},
                    {"type": "leg", "leg_id": l_after},
                ],
            },
        },
    )
    assert op_resp.status_code == 200, op_resp.text
    op = op_resp.json()

    sim = app_client.post(
        f"/api/routing/drafts/{did}/simulate",
        json={"template_id": "tpl-t34-par", "request_type": "TEXT_TOOL", "simulated_failures": [{"leg_id": l_sub, "error_class": "5xx"}]},
    ).json()
    assert sim["final_status"] == 200
    assert l_sub in sim["path_summary"] and l_after in sim["path_summary"] and " -> " in sim["path_summary"]

    com_resp = app_client.post(f"/api/routing/drafts/{did}/commit", json={"base_version": ver, "draft_revision": op["draft_revision"], "summary": "T34"})
    assert com_resp.status_code == 200, com_resp.text
    cli = seed_client_http(app_client, name="T34Cli", text_tool_template="tpl-t34-par")

    mock_upstream.script_responses("openai", [{"status_code": 502}, {"text": "after-ok"}])
    resp = send_chat_proxy_http(app_client, cli["token"])
    assert resp.status_code == 200, resp.text
    assert len(mock_upstream.requests) == 2

    for req in mock_upstream.requests:
        assert req.headers_lower.get("user-agent") == "InnerAgent/1.0"
        assert req.headers_lower.get("x-trace") == "inner"
        assert req.headers_lower.get("x-inner") == "1"
        assert req.headers_lower.get("x-outer") == "1"


# ===========================================================================
# T3-5: Override UA + Disabled Key + Turn Limit Stop 400 (E1 + E3 + E5)
# ===========================================================================


def test_v048_t3_override_ua_disabled_key_and_turn_limit_stop_400(app_client, isolated_env, run_nhctl, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="T35-P1", prefix="A", base_url=mock_upstream.base_url, ua_mode="override", user_agent="CodexOverride/0.39"), "provider")
    p2 = extract_id(seed_provider_http(app_client, name="T35-P2", prefix="B", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="T35-L1", model_id="gpt-5", max_requests_per_turn=3), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p2, leg_id="T35-L2", model_id="gpt-5-mini"), "leg")
    k_dis = extract_id(seed_key_http(app_client, leg_id=l1, secret="sk-t35-disabled", label="KDis", sort_order=1), "credential", "key")
    seed_key_http(app_client, leg_id=l1, secret="sk-t35-active", label="KAct", sort_order=2)
    seed_key_http(app_client, leg_id=l2, secret="sk-t35-l2", label="KL2")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-t35", "name": "T35"}),
            ("add_leg", {"template_id": "tpl-t35", "leg_id": l1}),
            ("add_leg", {"template_id": "tpl-t35", "leg_id": l2}),
            ("set_error_script", {"leg_id": l1, "preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}),
        ],
    )
    cli = seed_client_http(app_client, name="T35Cli", text_tool_template="tpl-t35")

    assert_cli_envelope(*run_nhctl(["key", "update", k_dis, "--status", "disabled", "--json"]))
    reload_app_snapshot(app_client, isolated_env)

    # Req 1: skips disabled key, uses active key with Override UA -> 200
    r1 = send_chat_proxy_http(app_client, cli["token"], session_id="s5", turn_id="t1", user_agent="curl/8.0")
    assert r1.status_code == 200, r1.text
    req1 = mock_upstream.last_request("openai")
    assert req1.org_key == "sk-t35-active"
    assert req1.headers_lower.get("user-agent") == "CodexOverride/0.39"

    # Req 2 same turn: hits turn_limit stop -> 400 (L2 never called, disabled key never called)
    r2 = send_chat_proxy_http(app_client, cli["token"], session_id="s5", turn_id="t1", user_agent="curl/8.0")
    assert r2.status_code == 400, r2.text
    assert len(mock_upstream.requests) == 1


# ===========================================================================
# T3-6: CLI Hook/Subchain/Simulate + Dual-Mode SSE + Live Proxy (E1+E4+E6+E7)
# ===========================================================================


def test_v048_t3_cli_hook_subchain_simulate_dual_mode_and_proxy(live_daemon, run_nhctl, mock_upstream) -> None:
    base_url, _port = live_daemon
    assert_cli_envelope(
        *run_nhctl(
            [
                "provider", "add", "--id", "p-t36", "--name", "T36Prov", "--prefix", "T",
                "--base-url", mock_upstream.base_url, "--protocol", "openai",
                "--ua-mode", "passthrough", "--max-requests-per-turn", "4", "--turn-limit-scope", "session", "--json",
            ]
        )
    )
    assert_cli_envelope(*run_nhctl(["leg", "add", "--id", "T36-L1", "--provider", "p-t36", "--name", "T36-L1", "--model", "gpt-5", "--json"]))
    assert_cli_envelope(*run_nhctl(["leg", "add", "--id", "T36-L2", "--provider", "p-t36", "--name", "T36-L2", "--model", "gpt-5-mini", "--json"]))
    assert_cli_envelope(*run_nhctl(["key", "add", "--leg", "T36-L1", "--type", "api_key", "--label", "K1", "--secret", "sk-t36-l1", "--json"]))
    assert_cli_envelope(*run_nhctl(["key", "add", "--leg", "T36-L2", "--type", "api_key", "--label", "K2", "--secret", "sk-t36-l2", "--json"]))

    v0 = assert_cli_envelope(*run_nhctl(["state", "show", "--json"]))["data"]["version"]
    d0 = assert_cli_envelope(*run_nhctl(["draft", "create", "--base-version", str(v0), "--json"]))["data"]["draft_id"]
    assert_cli_envelope(*run_nhctl(["draft", "template", "create", d0, "--id", "tpl-t36-sub", "--name", "T36Sub", "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "leg", "add", d0, "--template", "tpl-t36-sub", "--leg", "T36-L2", "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "template", "create", d0, "--id", "tpl-t36-main", "--name", "T36Main", "--json"]))
    assert_cli_envelope(
        *run_nhctl(
            [
                "draft", "hook", "add", d0, "--template", "tpl-t36-main", "--id", "hk-t36",
                "--hook-type", "override_ua", "--ua-mode", "override", "--user-agent", "LiveDaemonHook/4.0",
                "--headers-json", '{"X-T36":"live"}', "--json",
            ]
        )
    )
    assert_cli_envelope(*run_nhctl(["draft", "subchain", "add", d0, "--template", "tpl-t36-main", "--sub-template", "tpl-t36-sub", "--json"]))

    sim_cli = assert_cli_envelope(
        *run_nhctl(["draft", "simulate", d0, "--template", "tpl-t36-main", "--turn-requests", "1", "--turn-limit-scope", "session", "--json"])
    )["data"]
    assert sim_cli["final_status"] == 200 and sim_cli["leg_id"] == "T36-L2"

    with httpx.Client(trust_env=False, timeout=15.0) as http:
        # Verify REST simulator parity on the same draft before commit
        sim_rest = http.post(
            f"{base_url}/api/routing/drafts/{d0}/simulate",
            headers={"Origin": base_url},
            json={"template_id": "tpl-t36-main", "request_type": "TEXT_TOOL", "turn_request_count": 1, "turn_limit_scope": "session"},
        )
        assert sim_rest.status_code == 200 and sim_rest.json()["leg_id"] == sim_cli["leg_id"]

        ticket_resp = http.post(f"{base_url}/api/sse/ticket", headers={"Origin": base_url}, json={})
        assert ticket_resp.status_code == 200, ticket_resp.text
        ticket = ticket_resp.json()["ticket"]
        seen: list[str] = []
        with http.stream("GET", f"{base_url}/api/events?ticket={ticket}") as sse:
            assert sse.status_code == 200, sse.text
            line_iter = sse.iter_lines()
            for line in line_iter:
                if line.startswith("event:"):
                    ev = line.split(":", 1)[1].strip()
                    seen.append(ev)
                    if ev == "connected":
                        break

            com = assert_cli_envelope(*run_nhctl(["draft", "commit", d0, "--base-version", str(v0), "--summary", "T36 DualMode", "--json"]))["data"]
            assert com.get("daemon_synced") is True, com

            for line in line_iter:
                if line.startswith("event:"):
                    ev = line.split(":", 1)[1].strip()
                    seen.append(ev)
                    if ev == "routing_committed":
                        break

        assert "routing_committed" in seen

        cli_res = assert_cli_envelope(*run_nhctl(["client", "add", "--name", "T36Bot", "--template", "tpl-t36-main", "--json"]))["data"]
        tok = cli_res.get("token") or cli_res["client"]["token"]

        # Live proxy immediately uses committed hook + subchain without restart
        r_px = http.post(
            f"{base_url}/v1/chat/completions",
            headers={"Authorization": f"Bearer {tok}", "X-Session-Id": "s-t36", "X-Turn-Id": "t-1"},
            json={"model": "gpt-5", "messages": [{"role": "user", "content": "live"}], "stream": False},
        )
        assert r_px.status_code == 200, r_px.text
        up = mock_upstream.last_request("openai")
        assert up.org_key == "sk-t36-l2"
        assert up.headers_lower.get("user-agent") == "LiveDaemonHook/4.0"
        assert up.headers_lower.get("x-t36") == "live"


# ===========================================================================
# T3-7: Probe & Key Test Auto-Reactivation + Extra Headers (E1 + E3)
# ===========================================================================


def test_v048_t3_probe_auto_reactivation_and_extra_headers(app_client, mock_upstream) -> None:
    p1 = extract_id(
        seed_provider_http(
            app_client,
            name="T37-P1",
            prefix="A",
            base_url=mock_upstream.base_url,
            extra={
                "ua_mode": "override",
                "user_agent": "ProbeAgent/1.0",
                "extra_headers": {"X-Org-Env": "prod", "Authorization": "Bearer rogue"},
            },
        ),
        "provider",
    )
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="T37-L1", model_id="gpt-5"), "leg")
    k1 = extract_id(seed_key_http(app_client, leg_id=l1, secret="sk-t37-real-secret"), "credential", "key")
    commit_routing_ops_http(app_client, ops=[("create_template", {"id": "tpl-t37", "name": "T37"}), ("add_leg", {"template_id": "tpl-t37", "leg_id": l1})])
    cli = seed_client_http(app_client, name="T37Cli", text_tool_template="tpl-t37")

    # Kill K1 via 401
    mock_upstream.enqueue("openai", {"status_code": 401, "json_body": {"error": {"message": "401 kill"}}})
    assert send_chat_proxy_http(app_client, cli["token"]).status_code >= 400
    assert _get_key_from_catalog(app_client, l1, k1)["status"] == "dead"

    # Provider probe + key test both send ProbeAgent/1.0, X-Org-Env, and real Bearer
    mock_upstream.clear()
    assert app_client.post(f"/api/providers/{p1}/probe", json={}).status_code == 200
    pr = mock_upstream.last_request("models")
    assert pr.headers_lower.get("user-agent") == "ProbeAgent/1.0"
    assert pr.headers_lower.get("x-org-env") == "prod"
    assert pr.headers_lower.get("authorization") == "Bearer sk-t37-real-secret"

    mock_upstream.clear()
    kt = app_client.post(f"/api/keys/{k1}/test", json={})
    assert kt.status_code == 200, kt.text
    assert kt.json()["ok"] is True and kt.json().get("reactivated") is True
    kr = mock_upstream.last_request("models")
    assert kr.headers_lower.get("user-agent") == "ProbeAgent/1.0"
    assert kr.headers_lower.get("x-org-env") == "prod"
    assert kr.headers_lower.get("authorization") == "Bearer sk-t37-real-secret"

    cred = _get_key_from_catalog(app_client, l1, k1)
    assert cred["status"] == "active" and (cred.get("last_error") or "") == "" and float(cred.get("cooldown_until") or 0.0) <= 0.0

    # Immediate proxy traffic succeeds with X-Org-Env
    mock_upstream.clear()
    assert send_chat_proxy_http(app_client, cli["token"]).status_code == 200
    assert mock_upstream.last_request("openai").headers_lower.get("x-org-env") == "prod"


# ===========================================================================
# T3-8: Strict Ceiling Validation + Turn vs Session Scope (E5 + E7)
# ===========================================================================


def test_v048_t3_strict_ceiling_validation_and_turn_vs_session_scope(app_client, isolated_env, run_nhctl, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="T38-P1", prefix="A", base_url=mock_upstream.base_url), "provider")
    p2 = extract_id(seed_provider_http(app_client, name="T38-P2", prefix="B", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="T38-L1", model_id="gpt-5"), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p2, leg_id="T38-L2", model_id="gpt-5-mini"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-t38-l1")
    seed_key_http(app_client, leg_id=l2, secret="sk-t38-l2")

    # 1. Without ceiling, turn_limit=stop rejected across PATCH, draft ops, and CLI
    assert app_client.patch(f"/api/legs/{l1}", json={"error_script": {"preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}}).status_code in (400, 422)

    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-t38", "name": "T38"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-t38", "leg_id": l1}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-t38", "leg_id": l2}}).status_code == 200

    r_op = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_error_script", "args": {"leg_id": l1, "preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}},
    )
    if r_op.status_code == 200:
        assert app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()["valid"] is False
    else:
        assert r_op.status_code in (400, 422)

    c_cli, p_cli, o_cli, e_cli = run_nhctl(
        ["draft", "leg", "error-script", did, "--leg", l1, "--preset", "custom", "--rules-json", '[{"on":"turn_limit","action":"stop"}]', "--json"]
    )
    if c_cli == 0:
        assert assert_cli_envelope(*run_nhctl(["draft", "validate", did, "--json"]))["data"]["valid"] is False
    else:
        assert_cli_envelope(c_cli, p_cli, o_cli, e_cli, expected_ok=False, expected_exit=(2, 4))

    # 2. Configure L1 ceiling M=3 (allow=1) with turn_limit_scope="turn" -> now stop succeeds
    assert app_client.patch(f"/api/legs/{l1}", json={"max_requests_per_turn": 3, "turn_limit_scope": "turn"}).status_code == 200
    assert_cli_envelope(
        *run_nhctl(
            ["draft", "leg", "error-script", did, "--leg", l1, "--preset", "custom", "--rules-json", '[{"on":"turn_limit","action":"stop"}]', "--json"]
        )
    )
    assert_cli_envelope(*run_nhctl(["draft", "validate", did, "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "commit", did, "--base-version", str(ver), "--summary", "T38 turn stop", "--json"]))
    reload_app_snapshot(app_client, isolated_env)
    cli = seed_client_http(app_client, name="T38Cli", text_tool_template="tpl-t38")

    assert send_chat_proxy_http(app_client, cli["token"], session_id="s8", turn_id="t1").status_code == 200
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s8", turn_id="t1").status_code == 400
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s8", turn_id="t2").status_code == 200
