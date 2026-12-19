"""Tier 5 Adversarial Hardening E2E Tests for v0.4.8 (13 opaque-box scenarios).

Covers:
- Regressions for A1-A5 (hook UA ordering, diamond DAG dead-key skip + 403 CNA retry,
  simulator turn vs session scope divergence, concurrent PATCH disabled during /test probe,
  uppercase turn_limit STOP/RETURN_400 policy parity)
- Untested Tier-5 gaps B1-B8 from Challenger 1's report.

Strictly opaque-box: ZERO imports from `app.atoms.*`, ZERO skips, ZERO writes to data/nh_router.db.
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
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


def _get_key(client: Any, leg_id: str, cred_id: str) -> dict[str, Any]:
    cat = client.get("/api/routing/catalog")
    assert cat.status_code == 200, cat.text
    leg = next(lg for lg in cat.json()["legs"] if lg["id"] == leg_id)
    return next(c for c in leg["credentials"] if c["id"] == cred_id)


# ===========================================================================
# A1-A5 Regressions
# ===========================================================================


def test_t5_v048_a1_set_headers_ua_before_override_ua_and_reverse(app_client, mock_upstream) -> None:
    p1 = extract_id(
        seed_provider_http(app_client, name="A1Prov", prefix="A1", base_url=mock_upstream.base_url),
        "provider",
    )
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="A1-L1", model_id="gpt-5"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-a1-1111")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-a1-ovr", "name": "A1OverrideWins"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-a1-ovr",
                    "attr": "items",
                    "value": [
                        {"type": "hook", "hook_type": "set_headers", "id": "hk-rogue", "headers": {"user-agent": "RogueSetHdrUA/1.0"}},
                        {"type": "hook", "hook_type": "override_ua", "id": "hk-ovr", "ua_mode": "override", "user_agent": "OverrideHookUA/2.0"},
                        {"type": "leg", "leg_id": l1},
                    ],
                },
            ),
            ("create_template", {"id": "tpl-a1-hdr", "name": "A1LaterHeaderWins"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-a1-hdr",
                    "attr": "items",
                    "value": [
                        {"type": "hook", "hook_type": "override_ua", "id": "hk-ovr2", "ua_mode": "override", "user_agent": "OverrideHookUA/2.0"},
                        {"type": "hook", "hook_type": "set_headers", "id": "hk-later", "headers": {"user-agent": "LaterSetHdrUA/3.0"}},
                        {"type": "leg", "leg_id": l1},
                    ],
                },
            ),
        ],
    )
    c_ovr = seed_client_http(app_client, name="A1OvrCli", text_tool_template="tpl-a1-ovr")
    c_hdr = seed_client_http(app_client, name="A1HdrCli", text_tool_template="tpl-a1-hdr")

    r1 = send_chat_proxy_http(app_client, c_ovr["token"])
    assert r1.status_code == 200, r1.text
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "OverrideHookUA/2.0"

    r2 = send_chat_proxy_http(app_client, c_hdr["token"])
    assert r2.status_code == 200, r2.text
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "LaterSetHdrUA/3.0"


def test_t5_v048_a2_diamond_dag_dead_key_skipped_and_403_cna_retried(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="A2P1", prefix="A2", base_url=mock_upstream.base_url), "provider")
    l_shared = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="A2-Shared", model_id="gpt-5"), "leg")
    l_bak = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="A2-Bak", model_id="gpt-5-mini"), "leg")
    k_shared = extract_id(seed_key_http(app_client, leg_id=l_shared, secret="sk-d1-shared"), "credential", "key")
    seed_key_http(app_client, leg_id=l_bak, secret="sk-d2-ok")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("set_error_script", {"leg_id": l_shared, "preset": "custom", "rules": {"4xx": [{"action": "next_leg"}]}}),
            ("create_template", {"id": "tpl-a2-leaf", "name": "A2Leaf"}),
            ("add_leg", {"template_id": "tpl-a2-leaf", "leg_id": l_shared}),
            ("create_template", {"id": "tpl-a2-brA", "name": "A2BranchA"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-a2-brA",
                    "attr": "items",
                    "value": [
                        {"type": "hook", "hook_type": "override_ua", "id": "hk-a", "ua_mode": "override", "user_agent": "BranchA/1.0"},
                        {"type": "template", "template_id": "tpl-a2-leaf"},
                    ],
                },
            ),
            ("create_template", {"id": "tpl-a2-brB", "name": "A2BranchB"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-a2-brB",
                    "attr": "items",
                    "value": [
                        {"type": "hook", "hook_type": "override_ua", "id": "hk-b", "ua_mode": "override", "user_agent": "BranchB/1.0"},
                        {"type": "template", "template_id": "tpl-a2-leaf"},
                        {"type": "leg", "leg_id": l_bak},
                    ],
                },
            ),
            ("create_template", {"id": "tpl-a2-top", "name": "A2Top"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-a2-top",
                    "attr": "items",
                    "value": [
                        {"type": "template", "template_id": "tpl-a2-brA"},
                        {"type": "template", "template_id": "tpl-a2-brB"},
                    ],
                },
            ),
        ],
    )
    cli = seed_client_http(app_client, name="A2DiaCli", text_tool_template="tpl-a2-top")

    # 1. 403 client_not_allowed on BranchA keeps sk-d1-shared active so BranchB with BranchB/1.0 succeeds
    def _cna_gate(req):
        if req.org_key == "sk-d1-shared" and req.headers_lower.get("user-agent") == "BranchA/1.0":
            return {"status_code": 403, "json_body": {"error": {"message": "client_not_allowed"}}}
        return {"text": "branch-b-ok"}

    mock_upstream.script_responses("openai", [_cna_gate, _cna_gate])
    r_cna = send_chat_proxy_http(app_client, cli["token"])
    assert r_cna.status_code == 200, r_cna.text
    assert [r.org_key for r in mock_upstream.requests] == ["sk-d1-shared", "sk-d1-shared"]
    assert [r.headers_lower.get("user-agent") for r in mock_upstream.requests] == ["BranchA/1.0", "BranchB/1.0"]
    assert _get_key(app_client, l_shared, k_shared)["status"] == "active"

    # 2. 401 kills sk-d1-shared on BranchA -> BranchB skips dead sk-d1-shared -> goes straight to sk-d2-ok
    mock_upstream.clear()
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 401, "json_body": {"error": {"message": "invalid api key"}}},
            {"text": "backup-ok"},
        ],
    )
    r_dead = send_chat_proxy_http(app_client, cli["token"])
    assert r_dead.status_code == 200, r_dead.text
    assert [r.org_key for r in mock_upstream.requests] == ["sk-d1-shared", "sk-d2-ok"]
    assert _get_key(app_client, l_shared, k_shared)["status"] == "dead"


def test_t5_v048_a3_simulator_turn_vs_session_scope_divergence(app_client, run_nhctl, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="A3Prov", prefix="A3", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(
        seed_leg_http(app_client, provider_id=p1, leg_id="S-1", model_id="gpt-5", max_requests_per_turn=4, turn_limit_scope="session"),
        "leg",
    )
    l2 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="S-2", model_id="gpt-5-mini"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-a3-1")
    seed_key_http(app_client, leg_id=l2, secret="sk-a3-2")

    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-a3", "name": "A3"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-a3", "leg_id": l1}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-a3", "leg_id": l2}}).status_code == 200

    sim_turn = app_client.post(
        f"/api/routing/drafts/{did}/simulate",
        json={"template_id": "tpl-a3", "turn_request_count": 2, "turn_limit_scope": "turn"},
    )
    sim_sess = app_client.post(
        f"/api/routing/drafts/{did}/simulate",
        json={"template_id": "tpl-a3", "turn_request_count": 2, "turn_limit_scope": "session"},
    )
    assert sim_turn.status_code == 200 and sim_sess.status_code == 200
    assert sim_turn.json()["leg_id"] == "S-1"
    assert sim_sess.json()["leg_id"] == "S-2"

    cli_turn = assert_cli_envelope(*run_nhctl(["draft", "simulate", did, "--template", "tpl-a3", "--turn-requests", "2", "--turn-limit-scope", "turn", "--json"]))["data"]
    cli_sess = assert_cli_envelope(*run_nhctl(["draft", "simulate", did, "--template", "tpl-a3", "--turn-requests", "2", "--turn-limit-scope", "session", "--json"]))["data"]
    assert cli_turn["leg_id"] == "S-1"
    assert cli_sess["leg_id"] == "S-2"


def test_t5_v048_a4_concurrent_patch_disabled_during_key_test_probe(live_daemon, mock_upstream) -> None:
    base_url, _port = live_daemon
    with httpx.Client(base_url=base_url, headers={"Origin": base_url}, trust_env=False, timeout=15.0) as client:
        p1 = extract_id(seed_provider_http(client, name="A4RaceP", prefix="A4", base_url=mock_upstream.base_url), "provider")
        l1 = extract_id(seed_leg_http(client, provider_id=p1, leg_id="A4-L1", model_id="gpt-5"), "leg")
        k1 = extract_id(seed_key_http(client, leg_id=l1, secret="sk-a4-race"), "credential", "key")
        commit_routing_ops_http(client, ops=[("create_template", {"id": "tpl-a4", "name": "A4"}), ("add_leg", {"template_id": "tpl-a4", "leg_id": l1})])
        cli = seed_client_http(client, name="A4Cli", text_tool_template="tpl-a4")

        mock_upstream.enqueue("openai", {"status_code": 401, "json_body": {"error": {"message": "401 dead"}}})
        assert send_chat_proxy_http(client, cli["token"]).status_code >= 400
        assert _get_key(client, l1, k1)["status"] == "dead"

        mock_upstream.clear()
        probe_arrived = threading.Event()
        disable_done = threading.Event()

        def _hold_probe(_req: Any) -> dict[str, Any]:
            probe_arrived.set()
            assert disable_done.wait(timeout=8.0), "Timed out waiting for concurrent PATCH disabled"
            return {"models": ["gpt-5"]}

        mock_upstream.enqueue("models", _hold_probe)

        def _do_test() -> dict[str, Any]:
            with httpx.Client(base_url=base_url, headers={"Origin": base_url}, trust_env=False, timeout=15.0) as hc:
                r = hc.post(f"/api/keys/{k1}/test", json={})
                assert r.status_code == 200, r.text
                return r.json()

        def _do_disable() -> int:
            assert probe_arrived.wait(timeout=8.0), "Timed out waiting for upstream /v1/models probe"
            try:
                with httpx.Client(base_url=base_url, headers={"Origin": base_url}, trust_env=False, timeout=15.0) as hc:
                    r = hc.patch(f"/api/keys/{k1}", json={"status": "disabled"})
                    assert r.status_code == 200, r.text
                    return r.status_code
            finally:
                disable_done.set()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_test = pool.submit(_do_test)
            f_dis = pool.submit(_do_disable)
            assert f_dis.result() == 200
            res_test = f_test.result()

        assert res_test["ok"] is True
        assert res_test["reactivated"] is False
        assert _get_key(client, l1, k1)["status"] == "disabled"


def test_t5_v048_a5_uppercase_turn_limit_stop_action_enforced(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="A5Prov", prefix="A5", base_url=mock_upstream.base_url, max_requests_per_turn=3), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="A5-L1", model_id="gpt-5"), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="A5-L2", model_id="gpt-5-mini"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-a5-1")
    seed_key_http(app_client, leg_id=l2, secret="sk-a5-2")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-a5", "name": "A5"}),
            ("add_leg", {"template_id": "tpl-a5", "leg_id": l1}),
            ("add_leg", {"template_id": "tpl-a5", "leg_id": l2}),
        ],
    )
    # Full 7-class raw error_script stores mixed-case Return_400 verbatim in error_script_json
    raw_es = {
        "5xx": [{"action": "next_leg"}],
        "429": [{"action": "next_leg"}],
        "4xx": [{"action": "stop"}],
        "timeout": [{"action": "next_leg"}],
        "stream_error": [{"action": "stop"}],
        "key_exhausted": [{"action": "next_leg"}],
        "turn_limit": [{"action": " Return_400 "}],
    }
    assert app_client.patch(f"/api/legs/{l1}", json={"error_script": raw_es}).status_code == 200
    # Clearing provider ceiling MUST be rejected because repo_catalog_policy normalizes .strip().lower()
    r_clr = app_client.patch(f"/api/providers/{p1}", json={"max_requests_per_turn": None})
    assert r_clr.status_code == 400, r_clr.text

    cli = seed_client_http(app_client, name="A5Cli", text_tool_template="tpl-a5")
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-a5", turn_id="t-1").status_code == 200
    r_stop = send_chat_proxy_http(app_client, cli["token"], session_id="s-a5", turn_id="t-1")
    assert r_stop.status_code == 400, r_stop.text


# ===========================================================================
# B1-B8 Untested Tier-5 Gaps
# ===========================================================================


def test_t5_v048_b1_rc11_400_recovery_preserves_hook_ua_headers_and_beta_union(app_client, mock_upstream) -> None:
    p1 = extract_id(
        seed_provider_http(
            app_client,
            name="B1Ant",
            prefix="B1",
            base_url=mock_upstream.base_url,
            protocol="anthropic",
            protocol_capabilities={"origin_protocol": "anthropic", "thinking_api_style": "anthropic_adaptive", "anthropic_api_version": "2026-10-21"},
            extra={"extra_headers": {"X-Prov": "p"}},
        ),
        "provider",
    )
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="B1-L1", model_id="claude-sonnet-4"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-b1-anth")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-b1", "name": "B1"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-b1",
                    "attr": "items",
                    "value": [
                        {
                            "type": "hook",
                            "hook_type": "override_ua",
                            "id": "hk-b1",
                            "ua_mode": "override",
                            "user_agent": "HookRC11/9.0",
                            "headers": {"X-Hook": "h", "Anthropic-Beta": "hook-beta-1"},
                        },
                        {"type": "leg", "leg_id": l1},
                    ],
                },
            ),
        ],
    )
    cli = seed_client_http(app_client, name="B1Cli", text_tool_template="tpl-b1")
    mock_upstream.script_responses("anthropic", [{"rc11_error": "anthropic_prefix"}, {"text": "recovered-b1"}])

    r = app_client.post(
        "/v1/messages",
        headers={"x-api-key": cli["token"], "anthropic-beta": "inbound-beta-1"},
        json={
            "model": "claude-sonnet-4",
            "max_tokens": 1024,
            "thinking": {"type": "adaptive"},
            "messages": [
                {"role": "user", "content": "Go."},
                {"role": "assistant", "content": [{"type": "thinking", "thinking": "t", "signature": "sig_bad"}, {"type": "text", "text": "x"}]},
                {"role": "user", "content": "Continue."},
            ],
        },
    )
    assert r.status_code == 200, r.text
    assert len(mock_upstream.requests) == 2
    req0, req1 = mock_upstream.requests
    assert req0.headers_lower.get("user-agent") == "HookRC11/9.0"
    assert req1.headers_lower.get("user-agent") == "HookRC11/9.0"
    assert req1.headers_lower.get("x-hook") == "h"
    assert req1.headers_lower.get("x-prov") == "p"
    beta1 = req1.headers_lower.get("anthropic-beta", "")
    assert "inbound-beta-1" in beta1 and "hook-beta-1" in beta1 and "thinking-binding-controls-2026-08-01" in beta1


def test_t5_v048_b2_403_client_not_allowed_failover_across_hook_boundaries(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="B2P1", prefix="B2", base_url=mock_upstream.base_url, ua_mode="passthrough"), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="B2-L1", model_id="gpt-5"), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="B2-L2", model_id="gpt-5-mini"), "leg")
    k1 = extract_id(seed_key_http(app_client, leg_id=l1, secret="sk-b2-k1"), "credential", "key")
    seed_key_http(app_client, leg_id=l2, secret="sk-b2-k2")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("set_error_script", {"leg_id": l1, "preset": "custom", "rules": {"4xx": [{"action": "next_leg"}]}}),
            ("create_template", {"id": "tpl-b2", "name": "B2"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-b2",
                    "attr": "items",
                    "value": [
                        {"type": "leg", "leg_id": l1},
                        {"type": "hook", "hook_type": "override_ua", "id": "hk-b2", "ua_mode": "override", "user_agent": "HermesAgent/1.0"},
                        {"type": "leg", "leg_id": l2},
                    ],
                },
            ),
        ],
    )
    cli = seed_client_http(app_client, name="B2Cli", text_tool_template="tpl-b2")
    mock_upstream.script_responses(
        "openai",
        [{"status_code": 403, "json_body": {"error": {"message": "client_not_allowed"}}}, {"text": "b2-ok"}],
    )

    r = send_chat_proxy_http(app_client, cli["token"], user_agent="python-httpx/0.27")
    assert r.status_code == 200, r.text
    assert [req.headers_lower.get("user-agent") for req in mock_upstream.requests] == ["python-httpx/0.27", "HermesAgent/1.0"]
    assert _get_key(app_client, l1, k1)["status"] == "active"


def test_t5_v048_b3_provider_ceiling_clear_breaks_leg_stop_and_nested_subchain_409_fk(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="B3Prov", prefix="B3", base_url=mock_upstream.base_url, max_requests_per_turn=4), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="C-1", model_id="gpt-5"), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="C-2", model_id="gpt-5-mini"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-b3-1")
    seed_key_http(app_client, leg_id=l2, secret="sk-b3-2")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-b3-leaf", "name": "B3Leaf"}),
            ("add_leg", {"template_id": "tpl-b3-leaf", "leg_id": l1}),
            ("create_template", {"id": "tpl-b3-mid", "name": "B3Mid"}),
            ("set_attribute", {"template_id": "tpl-b3-mid", "attr": "items", "value": [{"type": "template", "template_id": "tpl-b3-leaf"}]}),
            ("create_template", {"id": "tpl-b3-top", "name": "B3Top"}),
            ("set_attribute", {"template_id": "tpl-b3-top", "attr": "items", "value": [{"type": "template", "template_id": "tpl-b3-mid"}, {"type": "leg", "leg_id": l2}]}),
        ],
    )

    # 1. Draft sets turn_limit->stop relying on provider ceiling, then provider ceiling is cleared concurrently -> validate False & commit 400
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    op_es = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_error_script", "args": {"leg_id": l1, "preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}},
    )
    assert op_es.status_code == 200, op_es.text
    rev = op_es.json()["draft_revision"]
    assert app_client.patch(f"/api/providers/{p1}", json={"max_requests_per_turn": None}).status_code == 200

    val = app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()
    assert val["valid"] is False and val["errors"]
    com = app_client.post(f"/api/routing/drafts/{did}/commit", json={"base_version": ver, "draft_revision": rev, "summary": "should fail"})
    assert com.status_code == 400, com.text
    assert app_client.delete(f"/api/routing/drafts/{did}").status_code == 200

    # 2. 2-level nested sub-template delete guard (draft op/validate rejects) & leg delete guard (409 -> 200)
    for bad_tpl in ("tpl-b3-mid", "tpl-b3-leaf"):
        d_del = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
        op_del = app_client.post(f"/api/routing/drafts/{d_del}/ops", json={"tool": "delete_template", "args": {"id": bad_tpl}})
        if op_del.status_code == 200:
            v_del = app_client.post(f"/api/routing/drafts/{d_del}/validate", json={}).json()
            assert v_del["valid"] is False and v_del["errors"]
        else:
            assert op_del.status_code in (400, 409, 422)
        assert app_client.delete(f"/api/routing/drafts/{d_del}").status_code == 200

    assert app_client.delete(f"/api/legs/{l2}").status_code == 409

    commit_routing_ops_http(
        app_client,
        ops=[("set_attribute", {"template_id": "tpl-b3-top", "attr": "items", "value": [{"type": "template", "template_id": "tpl-b3-mid"}]})],
    )
    assert app_client.delete(f"/api/legs/{l2}").status_code == 200


def test_t5_v048_b4_media_route_honors_hook_ua_and_custom_headers(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="B4MediaP", prefix="B4", base_url=mock_upstream.base_url), "provider")
    img_caps = {"TEXT": {"supported": True, "mode": "allow"}, "IMAGE": {"supported": True, "mode": "allow"}}
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="B4-Img", model_id="gpt-image-1", capabilities=img_caps), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-b4-img")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-b4", "name": "B4Media"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-b4",
                    "attr": "items",
                    "value": [
                        {
                            "type": "hook",
                            "hook_type": "override_ua",
                            "id": "hk-b4",
                            "ua_mode": "override",
                            "user_agent": "MediaHookUA/1.0",
                            "headers": {"X-Media-Hook": "yes"},
                        },
                        {"type": "leg", "leg_id": l1},
                    ],
                },
            ),
        ],
    )
    cli = seed_client_http(app_client, name="B4Cli", text_tool_template="tpl-b4")
    commit_routing_ops_http(app_client, ops=[("assign_template", {"client_id": cli["id"], "type": "IMAGE", "template": "tpl-b4"})])

    r = app_client.post(
        "/v1/images/generations",
        headers={"Authorization": f"Bearer {cli['token']}"},
        json={"model": "gpt-image-1", "prompt": "cat"},
    )
    assert r.status_code == 200, r.text
    req = mock_upstream.last_request("images")
    assert req is not None
    assert req.headers_lower.get("user-agent") == "MediaHookUA/1.0"
    assert req.headers_lower.get("x-media-hook") == "yes"


def test_t5_v048_b5_disabled_key_ceiling_vs_proxy_503_and_probe_reactivation(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="B5Prov", prefix="B5", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="B5-L1", model_id="gpt-5"), "leg")
    k_dis = extract_id(
        seed_key_http(app_client, leg_id=l1, secret="sk-b5-dis", status="disabled", max_requests_per_turn=4),
        "credential",
        "key",
    )
    commit_routing_ops_http(app_client, ops=[("create_template", {"id": "tpl-b5", "name": "B5"}), ("add_leg", {"template_id": "tpl-b5", "leg_id": l1})])
    cli = seed_client_http(app_client, name="B5Cli", text_tool_template="tpl-b5")

    # Active-ceiling guard allows turn_limit->stop because disabled cred has max_requests_per_turn=4
    r_es = app_client.patch(f"/api/legs/{l1}", json={"error_script": {"preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}})
    assert r_es.status_code == 200, r_es.text

    # Proxy returns 503 with 0 upstream hits because only cred is disabled
    r_px = send_chat_proxy_http(app_client, cli["token"])
    assert r_px.status_code == 503, r_px.text
    assert len(mock_upstream.requests) == 0

    # POST /api/keys/{id}/test reactivates disabled key on HTTP 200
    r_test = app_client.post(f"/api/keys/{k_dis}/test", json={})
    assert r_test.status_code == 200 and r_test.json()["ok"] is True and r_test.json()["reactivated"] is True
    assert send_chat_proxy_http(app_client, cli["token"]).status_code == 200


def test_t5_v048_b6_patch_leg_error_script_raw_partial_400_vs_preset_5xx_preserve(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="B6Prov", prefix="B6", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="B6-L1", model_id="gpt-5"), "leg")

    r_raw_partial = app_client.patch(f"/api/legs/{l1}", json={"error_script": {"5xx": [{"action": "stop"}]}})
    assert r_raw_partial.status_code == 400, r_raw_partial.text

    r_preset_only = app_client.patch(f"/api/legs/{l1}", json={"error_script_preset": "persistent"})
    assert r_preset_only.status_code == 200, r_preset_only.text
    assert r_preset_only.json()["error_script"]["5xx"] == [{"action": "retry", "times": 1}, {"action": "next_leg"}]


def test_t5_v048_b7_sse_reactive_turn_limit_pre_byte_400_vs_mid_stream_200_then_400(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="B7Prov", prefix="B7", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="B7-L1", model_id="gpt-5", max_requests_per_turn=10), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-b7-1")
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-b7", "name": "B7"}),
            ("add_leg", {"template_id": "tpl-b7", "leg_id": l1}),
            ("set_error_script", {"leg_id": l1, "preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}),
        ],
    )
    cli = seed_client_http(app_client, name="B7Cli", text_tool_template="tpl-b7")

    # 1. Pre-byte 400 turn limit -> immediate 400
    mock_upstream.enqueue("openai", {"status_code": 400, "json_body": {"error": {"message": "prompt turn limit exceeded"}}})
    r_pre = send_chat_proxy_http(app_client, cli["token"], session_id="s-b7-pre", turn_id="t-1", stream=True)
    assert r_pre.status_code == 400, r_pre.text

    # 2. Mid-stream SSE error chứa mã giới hạn có cấu trúc (BUG-06) -> 200 stream delivered, request sau cùng turn bị chặn chủ động bằng 400
    mock_upstream.clear()
    mock_upstream.enqueue(
        "openai",
        {
            "sse_chunks": [
                b'data: {"id":"c1","object":"chat.completion.chunk","model":"gpt-5","choices":[{"index":0,"delta":{"content":"hi"},"finish_reason":null}]}\n\n',
                b'event: error\ndata: {"type":"error","error":{"code":"session_turn_limit_exceeded","message":"prompt turn limit exceeded"}}\n\n',
            ]
        },
    )
    with app_client.stream(
        "POST",
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {cli['token']}", "X-Session-Id": "s-b7-mid", "X-Turn-Id": "t-1"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": True},
    ) as r_mid:
        assert r_mid.status_code == 200
        _ = "".join(r_mid.iter_text())
    assert len(mock_upstream.requests) == 1

    r_next = send_chat_proxy_http(app_client, cli["token"], session_id="s-b7-mid", turn_id="t-1", stream=True)
    assert r_next.status_code == 400, r_next.text
    assert len(mock_upstream.requests) == 1


def test_t5_v048_b8_fallback_turn_source_session_rotation_and_deferred_items_validation(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="B8Prov", prefix="B8", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="B8-L1", model_id="gpt-5", max_requests_per_turn=4, turn_limit_scope="session"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-f1", label="F1", sort_order=1, max_requests_per_turn=3, turn_limit_scope="session")
    seed_key_http(app_client, leg_id=l1, secret="sk-f2", label="F2", sort_order=2, max_requests_per_turn=3, turn_limit_scope="session")
    commit_routing_ops_http(app_client, ops=[("create_template", {"id": "tpl-b8", "name": "B8"}), ("add_leg", {"template_id": "tpl-b8", "leg_id": l1})])
    cli = seed_client_http(app_client, name="B8Cli", text_tool_template="tpl-b8")

    # Requests omit X-Turn-Id (turn_source="fallback") yet share X-Session-Id -> session scope rotates sk-f1 -> sk-f2
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-b8-fb").status_code == 200
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-b8-fb").status_code == 200
    assert [r.org_key for r in mock_upstream.requests] == ["sk-f1", "sk-f2"]

    # Sole-ceiling leg holding turn_limit -> stop rejects clearing max_requests_per_turn & deferred items validation
    l_sole = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="B8-Sole", model_id="gpt-5", max_requests_per_turn=3), "leg")
    assert app_client.patch(f"/api/legs/{l_sole}", json={"error_script": {"preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}}).status_code == 200
    assert app_client.patch(f"/api/legs/{l_sole}", json={"max_requests_per_turn": None}).status_code == 400
    assert app_client.patch(f"/api/legs/{l_sole}", json={"max_requests_per_turn": 0}).status_code == 400
    assert app_client.patch(f"/api/legs/{l_sole}", json={"allow_requests_per_turn": 0}).status_code == 400

    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-bad-items", "name": "BadItems"}}).status_code == 200
    r_bad = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_attribute", "args": {"template_id": "tpl-bad-items", "attr": "items", "value": [{"type": "template", "template_id": "NO-SUCH-TPL"}]}},
    )
    if r_bad.status_code == 200:
        val = app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()
        assert val["valid"] is False and val["errors"]
    else:
        assert r_bad.status_code in (400, 422)
