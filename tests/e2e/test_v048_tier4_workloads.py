"""Tier 4 Opaque-Box E2E Tests (v0.4.8): Real-World Application Workloads.

Covers 5 realistic end-to-end workloads combining E1-E7:
1. Xingchi Multi-Key Coding-Client Recovery & Session-Limit Sub-Chain Failover
2. Multi-Client Mixed-SDK Routing (Passthrough vs Fallback vs Hook-Overridden Sub-Chains)
3. Strict Quota-Gated Fail-Fast (`return_400`) vs Secondary Failover
4. On-Call Incident Recovery & Maintenance Lifecycle (`disabled`, `403`, `401`, probe reactivate)
5. Deep Composable Pipeline, Cycle Guard, Simulator & Version Undo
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
    send_chat_proxy_http,
)


def _get_key_from_catalog(client: Any, leg_id: str, cred_id: str) -> dict[str, Any]:
    cat = client.get("/api/routing/catalog")
    assert cat.status_code == 200, cat.text
    leg = next(lg for lg in cat.json()["legs"] if lg["id"] == leg_id)
    return next(c for c in leg["credentials"] if c["id"] == cred_id)


# ===========================================================================
# Workload 1: Xingchi Multi-Key Coding-Client Recovery & Session Failover
# ===========================================================================


def test_v048_t4_w1_xingchi_multi_key_coding_client_recovery(app_client, isolated_env, run_nhctl, mock_upstream) -> None:
    p_xc = extract_id(
        seed_provider_http(
            app_client,
            provider_id="prov-xingchi",
            name="XingchiGateway",
            prefix="X",
            base_url=mock_upstream.base_url,
            protocol="openai",
            ua_mode="passthrough",
        ),
        "provider",
    )
    p_bak = extract_id(
        seed_provider_http(
            app_client,
            provider_id="prov-bak",
            name="BackupTopup",
            prefix="B",
            base_url=mock_upstream.base_url,
            protocol="openai",
        ),
        "provider",
    )
    l_xc = extract_id(seed_leg_http(app_client, provider_id=p_xc, leg_id="L-Xingchi", model_id="gpt-5"), "leg")
    l_bak = extract_id(seed_leg_http(app_client, provider_id=p_bak, leg_id="L-Bak", model_id="gpt-5-mini"), "leg")
    xk1 = extract_id(seed_key_http(app_client, leg_id=l_xc, secret="sk-xc-k1-secret", label="X1", sort_order=1), "credential", "key")
    xk2 = extract_id(seed_key_http(app_client, leg_id=l_xc, secret="sk-xc-k2-secret", label="X2", sort_order=2), "credential", "key")
    seed_key_http(app_client, leg_id=l_bak, secret="sk-bak-secret", label="Bak")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("set_error_script", {"leg_id": l_xc, "preset": "custom", "rules": {"4xx": [{"action": "next_leg"}]}}),
            ("create_template", {"id": "tpl-bak-sub", "name": "BackupSub"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-bak-sub",
                    "attr": "items",
                    "value": [
                        {"type": "hook", "hook_type": "set_headers", "id": "hk-bak", "headers": {"X-Failover": "xingchi-session-cap"}},
                        {"type": "leg", "leg_id": l_bak},
                    ],
                },
            ),
            ("create_template", {"id": "tpl-xc-main", "name": "XingchiMain"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-xc-main",
                    "attr": "items",
                    "value": [
                        {"type": "leg", "leg_id": l_xc},
                        {"type": "template", "template_id": "tpl-bak-sub"},
                    ],
                },
            ),
        ],
        summary="Seed Xingchi + BackupSub",
    )
    cli = seed_client_http(app_client, name="HermesClient", text_tool_template="tpl-xc-main")
    tok = cli["token"]

    # Upstream enforces coding-client UA gate on Xingchi keys
    def _xingchi_gate(req):
        if req.org_key.startswith("sk-xc-"):
            ua = req.headers_lower.get("user-agent", "")
            if not (ua.startswith("HermesAgent/") or ua.startswith("ClaudeCode/")):
                return {"status_code": 403, "json_body": {"error": {"message": "client_not_allowed", "code": "client_not_allowed"}}}
            return {"text": f"xingchi-ok:{req.org_key}"}
        return {"text": "backup-ok"}

    mock_upstream.set_default("openai", text="backup-ok")

    # Phase A: Raw SDK UA hits 403 client_not_allowed -> jumps straight to BackupSub without killing/burning xk1/xk2
    mock_upstream.script_responses("openai", [_xingchi_gate, _xingchi_gate])
    r_a = send_chat_proxy_http(app_client, tok, session_id="sess-pre", turn_id="t-0", user_agent="python-httpx/0.27")
    assert r_a.status_code == 200, r_a.text
    assert [r.org_key for r in mock_upstream.requests] == ["sk-xc-k1-secret", "sk-bak-secret"]
    assert _get_key_from_catalog(app_client, l_xc, xk1)["status"] == "active"
    assert _get_key_from_catalog(app_client, l_xc, xk2)["status"] == "active"

    # Phase B: Simulate both Xingchi keys killed by upstream 401, then recover via CLI + REST probe
    mock_upstream.clear()
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 401, "json_body": {"error": {"message": "Key 1 expired"}}},
            {"status_code": 401, "json_body": {"error": {"message": "Key 2 expired"}}},
            {"text": "backup-while-dead"},
        ],
    )
    assert send_chat_proxy_http(app_client, tok, session_id="sess-kill", turn_id="t-0", user_agent="ClaudeCode/1.0").status_code == 200
    assert _get_key_from_catalog(app_client, l_xc, xk1)["status"] == "dead"
    assert _get_key_from_catalog(app_client, l_xc, xk2)["status"] == "dead"

    # Recover provider UA + session limit via CLI, reactivate xk1 via CLI, auto-reactivate xk2 via /test
    assert_cli_envelope(
        *run_nhctl(
            [
                "provider", "update", "prov-xingchi",
                "--ua-mode", "override",
                "--user-agent", "HermesAgent/1.0",
                "--headers-json", '{"X-Client-Suite":"xingchi"}',
                "--max-requests-per-turn", "4",
                "--turn-limit-scope", "session",
                "--json",
            ]
        )
    )
    assert_cli_envelope(*run_nhctl(["key", "update", xk1, "--status", "active", "--json"]))
    reload_app_snapshot(app_client, isolated_env)

    kt2 = app_client.post(f"/api/keys/{xk2}/test", json={})
    assert kt2.status_code == 200 and kt2.json()["ok"] is True and kt2.json().get("reactivated") is True
    assert _get_key_from_catalog(app_client, l_xc, xk1)["status"] == "active"
    assert _get_key_from_catalog(app_client, l_xc, xk2)["status"] == "active"

    # Phase C: Multi-turn session ceiling (allow=2 across turns) fails over to BackupSub on turn 3
    mock_upstream.clear()
    mock_upstream.script_responses("openai", [_xingchi_gate, _xingchi_gate, _xingchi_gate, _xingchi_gate])

    for turn_id in ("t-1", "t-2"):
        r_turn = send_chat_proxy_http(app_client, tok, session_id="sess-xc-1", turn_id=turn_id, user_agent="python-httpx/0.27")
        assert r_turn.status_code == 200, r_turn.text
        up = mock_upstream.last_request("openai")
        assert up.org_key == "sk-xc-k1-secret"
        assert up.headers_lower.get("user-agent") == "HermesAgent/1.0"
        assert up.headers_lower.get("x-client-suite") == "xingchi"

    # Turn 3 same session -> proactive session ceiling reached -> BackupSub
    r_t3 = send_chat_proxy_http(app_client, tok, session_id="sess-xc-1", turn_id="t-3", user_agent="python-httpx/0.27")
    assert r_t3.status_code == 200, r_t3.text
    up3 = mock_upstream.last_request("openai")
    assert up3.org_key == "sk-bak-secret"
    assert up3.headers_lower.get("x-failover") == "xingchi-session-cap"

    # Fresh session routes back to Xingchi
    r_new_sess = send_chat_proxy_http(app_client, tok, session_id="sess-xc-2", turn_id="t-1")
    assert r_new_sess.status_code == 200, r_new_sess.text
    assert mock_upstream.last_request("openai").org_key == "sk-xc-k1-secret"

    # Audit logs & zero leaked secrets
    turns = app_client.get("/api/logs/turns?page=1&page_size=25")
    assert turns.status_code == 200 and turns.json()["total"] >= 1
    exp = app_client.get("/api/logs/export?format=jsonl&view=requests")
    assert exp.status_code == 200
    for sec in ("sk-xc-k1-secret", "sk-xc-k2-secret", "sk-bak-secret", tok):
        assert sec not in exp.text


# ===========================================================================
# Workload 2: Mixed SDK Clients (Passthrough, Fallback & Vision Sub-Chain Hooks)
# ===========================================================================


def test_v048_t4_w2_mixed_sdk_clients_passthrough_fallback_and_hooks(app_client, mock_upstream) -> None:
    p_pass = extract_id(
        seed_provider_http(
            app_client,
            name="P-Pass",
            prefix="P",
            base_url=mock_upstream.base_url,
            extra={"ua_mode": "passthrough", "user_agent": "PassDefault/1.0"},
        ),
        "provider",
    )
    p_fall = extract_id(
        seed_provider_http(
            app_client,
            name="P-Fall",
            prefix="F",
            base_url=mock_upstream.base_url,
            extra={
                "ua_mode": "fallback",
                "user_agent": "FallbackCoder/1.0",
                "extra_headers": {"X-GW": "fall", "Authorization": "Bearer spoof"},
            },
        ),
        "provider",
    )

    text_only_caps = {
        "TEXT": {"supported": True, "mode": "allow"},
        "TOOL": {"supported": True, "mode": "allow"},
        "VISION": {"supported": False, "mode": "block"},
        "IMAGE": {"supported": False, "mode": "block"},
        "VIDEO": {"supported": False, "mode": "block"},
    }
    vision_caps = {
        "TEXT": {"supported": True, "mode": "allow"},
        "TOOL": {"supported": True, "mode": "allow"},
        "VISION": {"supported": True, "mode": "allow"},
        "IMAGE": {"supported": False, "mode": "block"},
        "VIDEO": {"supported": False, "mode": "block"},
    }

    l_pass = extract_id(seed_leg_http(app_client, provider_id=p_pass, leg_id="W2-Pass", model_id="gpt-5", capabilities=text_only_caps), "leg")
    l_fall_txt = extract_id(seed_leg_http(app_client, provider_id=p_fall, leg_id="W2-FallTxt", model_id="gpt-5", capabilities=text_only_caps), "leg")
    l_fall_vis = extract_id(seed_leg_http(app_client, provider_id=p_fall, leg_id="W2-FallVis", model_id="gpt-5", capabilities=vision_caps), "leg")
    seed_key_http(app_client, leg_id=l_pass, secret="sk-w2-pass")
    seed_key_http(app_client, leg_id=l_fall_txt, secret="sk-w2-falltxt")
    seed_key_http(app_client, leg_id=l_fall_vis, secret="sk-w2-fallvis")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-w2-pass", "name": "W2Pass"}),
            ("add_leg", {"template_id": "tpl-w2-pass", "leg_id": l_pass}),
            ("create_template", {"id": "tpl-w2-fall", "name": "W2Fall"}),
            ("add_leg", {"template_id": "tpl-w2-fall", "leg_id": l_fall_txt}),
            ("create_template", {"id": "tpl-w2-sub", "name": "W2Sub"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-w2-sub",
                    "attr": "items",
                    "value": [
                        {"type": "leg", "leg_id": l_fall_txt},
                        {"type": "hook", "hook_type": "set_headers", "id": "hk-w2-2", "headers": {"X-Stage": "sub"}},
                        {"type": "leg", "leg_id": l_fall_vis},
                    ],
                },
            ),
            ("create_template", {"id": "tpl-w2-mixed", "name": "W2Mixed"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-w2-mixed",
                    "attr": "items",
                    "value": [
                        {"type": "leg", "leg_id": l_pass},
                        {"type": "hook", "hook_type": "override_ua", "id": "hk-w2-1", "ua_mode": "override", "user_agent": "HookMid/3.0", "headers": {"X-Stage": "mid"}},
                        {"type": "template", "template_id": "tpl-w2-sub"},
                    ],
                },
            ),
        ],
    )
    c_pass = seed_client_http(app_client, name="W2PassCli", text_tool_template="tpl-w2-pass")
    c_fall = seed_client_http(app_client, name="W2FallCli", text_tool_template="tpl-w2-fall")
    c_mix = seed_client_http(app_client, name="W2MixCli", text_tool_template="tpl-w2-mixed")
    commit_routing_ops_http(
        app_client,
        ops=[("assign_template", {"client_id": c_mix["id"], "type": "VISION", "template": "tpl-w2-mixed"})],
    )

    # 1. Passthrough keeps ClaudeCode/2.1 and falls back on omitted UA
    assert send_chat_proxy_http(app_client, c_pass["token"], user_agent="ClaudeCode/2.1").status_code == 200
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "ClaudeCode/2.1"

    assert send_chat_proxy_http(app_client, c_pass["token"], omit_user_agent=True).status_code == 200
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "PassDefault/1.0"

    # 2. Fallback replaces raw SDK UAs while preserving Cursor/0.45 and never leaking spoofed auth
    for raw_ua in ("openai-python/1.50.0", "python-httpx/0.27.0", "curl/8.4.0", "axios/1.7.0", "undici"):
        assert send_chat_proxy_http(app_client, c_fall["token"], user_agent=raw_ua).status_code == 200
        req = mock_upstream.last_request("openai")
        assert req.headers_lower.get("user-agent") == "FallbackCoder/1.0"
        assert req.headers_lower.get("authorization") == "Bearer sk-w2-falltxt"

    assert send_chat_proxy_http(app_client, c_fall["token"], user_agent="Cursor/0.45").status_code == 200
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "Cursor/0.45"

    # 3. Vision request skips L-Pass & L-FallTxt, picks up Hook1 + Hook2, hits L-FallVis
    mock_upstream.clear()
    r_vis = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {c_mix['token']}", "User-Agent": "python-httpx/0.27"},
        json={
            "model": "gpt-5",
            "stream": False,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Describe"},
                        {"type": "image_url", "image_url": {"url": "https://example.com/a.png"}},
                    ],
                }
            ],
        },
    )
    assert r_vis.status_code == 200, r_vis.text
    req_vis = mock_upstream.last_request("openai")
    assert req_vis.org_key == "sk-w2-fallvis"
    assert req_vis.headers_lower.get("user-agent") == "HookMid/3.0"
    assert req_vis.headers_lower.get("x-gw") == "fall"
    assert req_vis.headers_lower.get("x-stage") == "sub"


# ===========================================================================
# Workload 3: Strict Quota-Gated Fail-Fast (`stop`) vs Secondary Failover
# ===========================================================================


def test_v048_t4_w3_strict_quota_gated_fail_fast_vs_secondary_failover(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="W3-Pri", prefix="P", base_url=mock_upstream.base_url), "provider")
    p2 = extract_id(seed_provider_http(app_client, name="W3-Bak", prefix="B", base_url=mock_upstream.base_url), "provider")

    l_strict = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="W3-Strict", model_id="gpt-5", max_requests_per_turn=3, turn_limit_scope="session"), "leg")
    l_res = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="W3-Resilient", model_id="gpt-5", max_requests_per_turn=3, turn_limit_scope="session"), "leg")
    l_bak = extract_id(seed_leg_http(app_client, provider_id=p2, leg_id="W3-Backup", model_id="gpt-5-mini"), "leg")
    seed_key_http(app_client, leg_id=l_strict, secret="sk-w3-strict")
    seed_key_http(app_client, leg_id=l_res, secret="sk-w3-res")
    seed_key_http(app_client, leg_id=l_bak, secret="sk-w3-bak")

    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    for tid, leg_a in (("tpl-w3-strict", l_strict), ("tpl-w3-res", l_res)):
        assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": tid, "name": tid}}).status_code == 200
        assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": leg_a}}).status_code == 200
        assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": l_bak}}).status_code == 200

    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "set_error_script", "args": {"leg_id": l_strict, "preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}}).status_code == 200
    op_end_resp = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "set_error_script", "args": {"leg_id": l_res, "preset": "custom", "rules": {"turn_limit": [{"action": "next_leg"}]}}})
    assert op_end_resp.status_code == 200, op_end_resp.text
    op_end = op_end_resp.json()

    # Simulator confirms strict 400 vs resilient 200 failover
    sim_strict = app_client.post(f"/api/routing/drafts/{did}/simulate", json={"template_id": "tpl-w3-strict", "turn_request_count": 1, "turn_limit_scope": "session"}).json()
    assert sim_strict["final_status"] == 400
    sim_res = app_client.post(f"/api/routing/drafts/{did}/simulate", json={"template_id": "tpl-w3-res", "turn_request_count": 1, "turn_limit_scope": "session"}).json()
    assert sim_res["final_status"] == 200 and sim_res["leg_id"] == l_bak

    com_resp = app_client.post(f"/api/routing/drafts/{did}/commit", json={"base_version": ver, "draft_revision": op_end["draft_revision"], "summary": "W3"})
    assert com_resp.status_code == 200, com_resp.text
    c_strict = seed_client_http(app_client, name="StrictClient", text_tool_template="tpl-w3-strict")
    c_res = seed_client_http(app_client, name="ResilientClient", text_tool_template="tpl-w3-res")

    # StrictClient proactive ceiling -> 200 then 400 (L-Backup never called)
    assert send_chat_proxy_http(app_client, c_strict["token"], session_id="sess-strict", turn_id="t-1").status_code == 200
    assert send_chat_proxy_http(app_client, c_strict["token"], session_id="sess-strict", turn_id="t-2").status_code == 400
    assert len(mock_upstream.requests) == 1

    # StrictClient reactive session_turn_limit_exceeded on fresh session -> immediate 400 + cached 400
    mock_upstream.clear()
    mock_upstream.enqueue("openai", {"status_code": 400, "json_body": {"error": {"message": "session_turn_limit_exceeded"}}})
    assert send_chat_proxy_http(app_client, c_strict["token"], session_id="sess-strict-re", turn_id="t-1").status_code == 400
    assert send_chat_proxy_http(app_client, c_strict["token"], session_id="sess-strict-re", turn_id="t-2").status_code == 400
    assert len(mock_upstream.requests) == 1

    # ResilientClient -> 200 on primary then 200 failover to L-Backup
    mock_upstream.clear()
    assert send_chat_proxy_http(app_client, c_res["token"], session_id="sess-res", turn_id="t-1").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-w3-res"
    assert send_chat_proxy_http(app_client, c_res["token"], session_id="sess-res", turn_id="t-2").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-w3-bak"


# ===========================================================================
# Workload 4: On-Call Incident Recovery & Maintenance Lifecycle
# ===========================================================================


def test_v048_t4_w4_incident_recovery_and_maintenance_lifecycle(app_client, isolated_env, run_nhctl, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="W4-P1", prefix="A", base_url=mock_upstream.base_url), "provider")
    p2 = extract_id(seed_provider_http(app_client, name="W4-P2", prefix="B", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="W4-L1", model_id="gpt-5"), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p2, leg_id="W4-L2", model_id="gpt-5-mini"), "leg")

    k_maint = extract_id(seed_key_http(app_client, leg_id=l1, secret="sk-w4-maint", label="Maint", sort_order=1), "credential", "key")
    k_pri = extract_id(seed_key_http(app_client, leg_id=l1, secret="sk-w4-pri", label="Pri", sort_order=2), "credential", "key")
    k_sec = extract_id(seed_key_http(app_client, leg_id=l1, secret="sk-w4-sec", label="Sec", sort_order=3), "credential", "key")
    seed_key_http(app_client, leg_id=l2, secret="sk-w4-bak", label="Bak")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("set_error_script", {"leg_id": l1, "preset": "custom", "rules": {"4xx": [{"action": "next_leg"}]}}),
            ("create_template", {"id": "tpl-w4", "name": "W4Incident"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-w4",
                    "attr": "items",
                    "value": [
                        {"type": "hook", "hook_type": "set_headers", "id": "hk-w4", "headers": {"X-Pool": "prod"}},
                        {"type": "leg", "leg_id": l1},
                        {"type": "leg", "leg_id": l2},
                    ],
                },
            ),
        ],
    )
    cli = seed_client_http(app_client, name="W4Cli", text_tool_template="tpl-w4")

    # 1. Disable k_maint -> traffic skips k_maint and uses k_pri
    assert app_client.patch(f"/api/keys/{k_maint}", json={"status": "disabled"}).status_code == 200
    assert send_chat_proxy_http(app_client, cli["token"]).status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-w4-pri"

    # 2. 403 client_not_allowed on L1 -> jumps straight to L2, leaving k_pri & k_sec active (k_sec NOT burned)
    mock_upstream.clear()
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 403, "json_body": {"error": {"code": "client_not_allowed", "message": "client_not_allowed"}}},
            {"text": "l2-ok"},
        ],
    )
    assert send_chat_proxy_http(app_client, cli["token"]).status_code == 200
    assert [r.org_key for r in mock_upstream.requests] == ["sk-w4-pri", "sk-w4-bak"]
    assert _get_key_from_catalog(app_client, l1, k_pri)["status"] == "active"
    assert _get_key_from_catalog(app_client, l1, k_sec)["status"] == "active"

    # 3. k_pri hits 401 -> marked dead -> probe test reactivates it
    mock_upstream.clear()
    mock_upstream.script_responses("openai", [{"status_code": 401, "json_body": {"error": {"message": "Rotated"}}}, {"text": "sec-ok"}])
    assert send_chat_proxy_http(app_client, cli["token"]).status_code == 200
    assert _get_key_from_catalog(app_client, l1, k_pri)["status"] == "dead"

    t_resp = app_client.post(f"/api/keys/{k_pri}/test", json={})
    assert t_resp.status_code == 200 and t_resp.json()["ok"] is True and t_resp.json().get("reactivated") is True
    assert _get_key_from_catalog(app_client, l1, k_pri)["status"] == "active"

    # 4. Re-enable k_maint via CLI + reload -> k_maint serves again with X-Pool: prod
    assert_cli_envelope(*run_nhctl(["key", "update", k_maint, "--status", "active", "--json"]))
    reload_app_snapshot(app_client, isolated_env)
    mock_upstream.clear()
    assert send_chat_proxy_http(app_client, cli["token"]).status_code == 200
    req_fin = mock_upstream.last_request("openai")
    assert req_fin.org_key == "sk-w4-maint"
    assert req_fin.headers_lower.get("x-pool") == "prod"


# ===========================================================================
# Workload 5: Deep Composable Pipeline, Cycle Guard & Version Undo
# ===========================================================================


def test_v048_t4_w5_deep_composable_pipeline_cycle_guard_and_undo(app_client, isolated_env, run_nhctl, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="W5-P1", prefix="A", base_url=mock_upstream.base_url), "provider")
    l_leaf = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="W5-Leaf", model_id="gpt-5", max_requests_per_turn=3, turn_limit_scope="turn"), "leg")
    l_mid = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="W5-Mid", model_id="gpt-5-mini", max_requests_per_turn=5, turn_limit_scope="session"), "leg")
    l_fin = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="W5-Final", model_id="gpt-5-nano"), "leg")
    seed_key_http(app_client, leg_id=l_leaf, secret="sk-w5-leaf")
    seed_key_http(app_client, leg_id=l_mid, secret="sk-w5-mid")
    seed_key_http(app_client, leg_id=l_fin, secret="sk-w5-final")

    # Baseline committed version before composable pipeline (for undo test)
    commit_routing_ops_http(
        app_client,
        ops=[("create_template", {"id": "tpl-w5-base", "name": "W5Base"}), ("add_leg", {"template_id": "tpl-w5-base", "leg_id": l_fin})],
        summary="W5 baseline",
    )
    cli = seed_client_http(app_client, name="W5Cli", text_tool_template="tpl-w5-base")

    # Commit 3-level composable pipeline: tpl-root -> sub(tpl-mid -> sub(tpl-leaf))
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-w5-leaf", "name": "W5Leaf"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-w5-leaf",
                    "attr": "items",
                    "value": [
                        {"type": "hook", "hook_type": "set_headers", "id": "hk-leaf", "headers": {"X-Tier": "leaf"}},
                        {"type": "leg", "leg_id": l_leaf},
                    ],
                },
            ),
            ("create_template", {"id": "tpl-w5-mid", "name": "W5Mid"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-w5-mid",
                    "attr": "items",
                    "value": [
                        {"type": "hook", "hook_type": "override_ua", "id": "hk-mid", "ua_mode": "override", "user_agent": "MidAgent/1.0"},
                        {"type": "template", "template_id": "tpl-w5-leaf"},
                        {"type": "leg", "leg_id": l_mid},
                    ],
                },
            ),
            ("create_template", {"id": "tpl-w5-root", "name": "W5Root"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-w5-root",
                    "attr": "items",
                    "value": [
                        {"type": "hook", "hook_type": "set_headers", "id": "hk-root", "headers": {"X-Root": "1", "X-Tier": "root"}},
                        {"type": "template", "template_id": "tpl-w5-mid"},
                        {"type": "leg", "leg_id": l_fin},
                    ],
                },
            ),
            ("assign_template", {"client_id": cli["id"], "type": "TEXT_TOOL", "template": "tpl-w5-root"}),
        ],
        summary="W5 composable pipeline",
    )

    # Throwaway draft attempting cycle tpl-w5-leaf -> tpl-w5-root must fail validation
    ver_cur = app_client.get("/api/routing/state").json()["version"]
    d_bad = app_client.post("/api/routing/drafts", json={"base_version": ver_cur}).json()["draft_id"]
    r_cyc = app_client.post(
        f"/api/routing/drafts/{d_bad}/ops",
        json={"tool": "add_leg", "args": {"template_id": "tpl-w5-leaf", "item": {"type": "template", "template_id": "tpl-w5-root"}}},
    )
    if r_cyc.status_code == 200:
        assert app_client.post(f"/api/routing/drafts/{d_bad}/validate", json={}).json()["valid"] is False
    else:
        assert r_cyc.status_code in (400, 422)
    assert app_client.delete(f"/api/routing/drafts/{d_bad}").status_code == 200

    # Simulator checks across turn_request_count=0 (Leaf, allow=1), 1 (Mid, allow=3), and 3 (Final)
    d_sim = app_client.post("/api/routing/drafts", json={"base_version": ver_cur}).json()["draft_id"]
    assert app_client.post(f"/api/routing/drafts/{d_sim}/ops", json={"tool": "set_attribute", "args": {"leg_id": l_fin, "attr": "max_context", "value": 190000}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{d_sim}/simulate", json={"template_id": "tpl-w5-root", "turn_request_count": 0}).json()["leg_id"] == l_leaf
    assert app_client.post(f"/api/routing/drafts/{d_sim}/simulate", json={"template_id": "tpl-w5-root", "turn_request_count": 1}).json()["leg_id"] == l_mid
    assert app_client.post(f"/api/routing/drafts/{d_sim}/simulate", json={"template_id": "tpl-w5-root", "turn_request_count": 3, "turn_limit_scope": "session"}).json()["leg_id"] == l_fin
    assert app_client.delete(f"/api/routing/drafts/{d_sim}").status_code == 200

    # Runtime 3-stage failover across turn & session limits + header precedence
    # Call 1 (s1, t1) -> L-Leaf (leaf turn count=1/1)
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-w5", turn_id="t-1").status_code == 200
    r1 = mock_upstream.last_request("openai")
    assert r1.org_key == "sk-w5-leaf"
    assert r1.headers_lower.get("x-root") == "1"
    assert r1.headers_lower.get("x-tier") == "leaf"
    assert r1.headers_lower.get("user-agent") == "MidAgent/1.0"

    # Calls 2..4 (s1, t1) -> L-Leaf turn limit exhausted -> L-Mid (session allow=3)
    for _ in range(3):
        assert send_chat_proxy_http(app_client, cli["token"], session_id="s-w5", turn_id="t-1").status_code == 200
        assert mock_upstream.last_request("openai").org_key == "sk-w5-mid"

    # Call 5 (s1, t1) -> both L-Leaf (turn) and L-Mid (session) exhausted -> L-Final
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-w5", turn_id="t-1").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-w5-final"

    # Undo via CLI -> restores baseline tpl-w5-base on W5Cli
    assert_cli_envelope(*run_nhctl(["version", "undo", "--json"]))
    reload_app_snapshot(app_client, isolated_env)
    cli_after = next(c for c in app_client.get("/api/clients").json()["clients"] if c["id"] == cli["id"])
    assert cli_after["assignments"]["TEXT_TOOL"] == "tpl-w5-base"
    mock_upstream.clear()
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-w5-after", turn_id="t-1", user_agent="Cursor/1.0").status_code == 200
    after_req = mock_upstream.last_request("openai")
    assert after_req.org_key == "sk-w5-final"
    assert "x-root" not in after_req.headers_lower
    assert after_req.headers_lower.get("user-agent") == "Cursor/1.0"
