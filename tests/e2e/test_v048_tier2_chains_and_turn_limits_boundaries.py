"""Tier 2 Opaque-Box E2E Boundary & Error Tests (v0.4.8): Hooks, Turn Limits, Sub-Chains & Scopes.

Covers:
- E4: Chain Hook Node Boundaries, Sanitization, Validation & Undo (6 tests)
- E5: Per-Leg `error_script` `turn_limit` Strict Ceiling, Legacy 6-Class Compat & SSE 400 (6 tests)
- E6: Composable Sub-Chain Cycles, Diamond DAG, Empty/Missing Targets & Shared Legs (6 tests)
- E7: `turn_limit_scope` Boundaries, Formula, Concurrency, Mixed Scopes & Fingerprint Fallback (6 tests)
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

from tests.e2e.conftest import (
    assert_cli_envelope,
    commit_routing_ops_http,
    extract_id,
    seed_client_http,
    seed_key_http,
    seed_leg_http,
    seed_provider_http,
    send_chat_proxy_http,
)


def _seed_2leg(
    app_client: Any,
    mock_upstream: Any,
    *,
    prefix: str,
    p1_extra: dict[str, Any] | None = None,
    l1_extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    p1 = extract_id(seed_provider_http(app_client, name=f"{prefix}-P1", prefix="A", base_url=mock_upstream.base_url, **(p1_extra or {})), "provider")
    p2 = extract_id(seed_provider_http(app_client, name=f"{prefix}-P2", prefix="B", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id=f"{prefix}-L1", model_id="gpt-5", **(l1_extra or {})), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p2, leg_id=f"{prefix}-L2", model_id="gpt-5-mini"), "leg")
    k1 = extract_id(seed_key_http(app_client, leg_id=l1, secret=f"sk-{prefix.lower()}-k1"), "credential", "key")
    k2 = extract_id(seed_key_http(app_client, leg_id=l2, secret=f"sk-{prefix.lower()}-k2"), "credential", "key")
    return {"p1": p1, "p2": p2, "l1": l1, "l2": l2, "k1": k1, "k2": k2}


# ===========================================================================
# E4 — Chain Hook Boundaries (6 tests)
# ===========================================================================


def test_v048_t2_e4_hook_only_template_without_legs_rejected_by_validate(app_client, mock_upstream) -> None:
    _seed_2leg(app_client, mock_upstream, prefix="E4HookOnly")
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]

    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-hook-only", "name": "HookOnly"}}).status_code == 200
    assert app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={
            "tool": "set_attribute",
            "args": {
                "template_id": "tpl-hook-only",
                "attr": "items",
                "value": [{"type": "hook", "hook_type": "set_headers", "id": "hk-only", "headers": {"X-Only": "1"}}],
            },
        },
    ).status_code == 200
    val = app_client.post(f"/api/routing/drafts/{did}/validate", json={})
    assert val.status_code == 200 and val.json()["valid"] is False, val.text


def test_v048_t2_e4_invalid_hook_type_ua_mode_or_crlf_headers_rejected(app_client, run_nhctl, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E4BadHk")
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-bad-hk", "name": "BadHk"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-bad-hk", "leg_id": base["l1"]}}).status_code == 200

    bad_hooks = [
        {"type": "hook", "hook_type": "arbitrary_exec", "id": "hk-bad1"},
        {"type": "hook", "hook_type": "override_ua", "id": "hk-bad2", "ua_mode": "invalid_mode", "user_agent": "A/1"},
        {"type": "hook", "hook_type": "set_headers", "id": "hk-bad3", "headers": {"X-Bad": "val\r\nEvil: 1"}},
    ]
    for bad in bad_hooks:
        r = app_client.post(
            f"/api/routing/drafts/{did}/ops",
            json={"tool": "add_leg", "args": {"template_id": "tpl-bad-hk", "item": bad}},
        )
        if r.status_code == 200:
            v = app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()
            assert v["valid"] is False, f"Invalid hook {bad} must be rejected at ops or validate"
        else:
            assert r.status_code in (400, 422), r.text

    c, p, o, e = run_nhctl(
        [
            "draft", "hook", "add", did, "--template", "tpl-bad-hk",
            "--hook-type", "bogus_hook", "--json",
        ]
    )
    assert_cli_envelope(c, p, o, e, expected_ok=False, expected_exit=2)


def test_v048_t2_e4_hook_strips_auth_and_hop_by_hop_headers_at_runtime(app_client, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E4Strip")
    items = [
        {
            "type": "hook",
            "hook_type": "set_headers",
            "id": "hk-strip",
            "headers": {
                "Authorization": "Bearer spoof-auth",
                "x-api-key": "spoof-ant",
                "Host": "evil.local",
                "Connection": "close",
                "X-Safe": "ok",
            },
        },
        {"type": "leg", "leg_id": base["l1"]},
    ]
    commit_routing_ops_http(
        app_client,
        ops=[("create_template", {"id": "tpl-e4-strip", "name": "Strip"}), ("set_attribute", {"template_id": "tpl-e4-strip", "attr": "items", "value": items})],
    )
    cli = seed_client_http(app_client, name="E4StripCli", text_tool_template="tpl-e4-strip")

    r = send_chat_proxy_http(app_client, cli["token"])
    assert r.status_code == 200, r.text
    req = mock_upstream.last_request("openai")
    assert req.headers_lower.get("authorization") == "Bearer sk-e4strip-k1"
    assert "x-api-key" not in req.headers_lower
    assert req.headers_lower.get("host") != "evil.local"
    assert req.headers_lower.get("x-safe") == "ok"


def test_v048_t2_e4_hook_at_end_of_chain_does_not_affect_preceding_legs(app_client, mock_upstream) -> None:
    base = _seed_2leg(
        app_client,
        mock_upstream,
        prefix="E4Tail",
        p1_extra={"extra": {"ua_mode": "override", "user_agent": "ProviderBefore/1.0"}},
    )
    items = [
        {"type": "leg", "leg_id": base["l1"]},
        {"type": "hook", "hook_type": "override_ua", "id": "hk-tail", "ua_mode": "override", "user_agent": "Tail/1.0"},
    ]
    commit_routing_ops_http(
        app_client,
        ops=[("create_template", {"id": "tpl-e4-tail", "name": "Tail"}), ("set_attribute", {"template_id": "tpl-e4-tail", "attr": "items", "value": items})],
    )
    cli = seed_client_http(app_client, name="E4TailCli", text_tool_template="tpl-e4-tail")

    assert send_chat_proxy_http(app_client, cli["token"]).status_code == 200
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "ProviderBefore/1.0"


def test_v048_t2_e4_hook_out_of_bounds_move_or_missing_remove_rejected(app_client, run_nhctl, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E4Oob")
    v0 = assert_cli_envelope(*run_nhctl(["state", "show", "--json"]))["data"]["version"]
    did = assert_cli_envelope(*run_nhctl(["draft", "create", "--base-version", str(v0), "--json"]))["data"]["draft_id"]

    assert_cli_envelope(*run_nhctl(["draft", "template", "create", did, "--id", "tpl-e4-oob", "--name", "Oob", "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "leg", "add", did, "--template", "tpl-e4-oob", "--leg", base["l1"], "--json"]))
    assert_cli_envelope(
        *run_nhctl(["draft", "hook", "add", did, "--template", "tpl-e4-oob", "--id", "hk-oob", "--hook-type", "set_headers", "--headers-json", '{"X-A":"1"}', "--json"])
    )

    c_mv, p_mv, o_mv, e_mv = run_nhctl(["draft", "hook", "move", did, "--template", "tpl-e4-oob", "--id", "hk-oob", "--pos", "99", "--json"])
    assert_cli_envelope(c_mv, p_mv, o_mv, e_mv, expected_ok=False, expected_exit=(2, 3))

    c_rm, p_rm, o_rm, e_rm = run_nhctl(["draft", "hook", "remove", did, "--template", "tpl-e4-oob", "--id", "hk-missing-99", "--json"])
    assert_cli_envelope(c_rm, p_rm, o_rm, e_rm, expected_ok=False, expected_exit=(2, 3))

    c_up, p_up, o_up, e_up = run_nhctl(["draft", "hook", "update", did, "--template", "tpl-e4-oob", "--id", "hk-missing-99", "--user-agent", "X/1", "--json"])
    assert_cli_envelope(c_up, p_up, o_up, e_up, expected_ok=False, expected_exit=(2, 3))


def test_v048_t2_e4_hook_undo_version_restores_chain_without_hook(app_client, mock_upstream) -> None:
    base = _seed_2leg(
        app_client,
        mock_upstream,
        prefix="E4Undo",
        p1_extra={"extra": {"ua_mode": "override", "user_agent": "BaseProv/1.0"}},
    )
    commit_routing_ops_http(
        app_client,
        ops=[("create_template", {"id": "tpl-e4-undo", "name": "UndoBase"}), ("add_leg", {"template_id": "tpl-e4-undo", "leg_id": base["l1"]})],
        summary="v1 without hook",
    )
    cli = seed_client_http(app_client, name="E4UndoCli", text_tool_template="tpl-e4-undo")

    # Commit hook version
    commit_routing_ops_http(
        app_client,
        ops=[
            (
                "set_attribute",
                {
                    "template_id": "tpl-e4-undo",
                    "attr": "items",
                    "value": [
                        {"type": "hook", "hook_type": "override_ua", "id": "hk-u", "ua_mode": "override", "user_agent": "HookUndo/2.0"},
                        {"type": "leg", "leg_id": base["l1"]},
                    ],
                },
            )
        ],
        summary="v2 with hook",
    )
    assert send_chat_proxy_http(app_client, cli["token"]).status_code == 200
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "HookUndo/2.0"

    # Undo -> reverts to Provider UA
    assert app_client.post("/api/routing/undo", json={}).status_code == 200
    mock_upstream.clear()
    assert send_chat_proxy_http(app_client, cli["token"]).status_code == 200
    assert mock_upstream.last_request("openai").headers_lower.get("user-agent") == "BaseProv/1.0"


# ===========================================================================
# E5 — Per-Leg `error_script` `turn_limit` Boundaries (6 tests)
# ===========================================================================


def test_v048_t2_e5_strict_ceiling_rejects_turn_limit_stop_when_no_ceiling_configured(app_client, run_nhctl, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E5StrictNo")
    stop_rules = {"turn_limit": [{"action": "stop"}]}

    # 1. Direct REST PATCH /api/legs/{id} rejected
    r_patch = app_client.patch(f"/api/legs/{base['l1']}", json={"error_script": {"preset": "custom", "rules": stop_rules}})
    assert r_patch.status_code in (400, 422), r_patch.text

    # 2. Draft ops set_error_script or validate rejected
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-e5-no", "name": "NoCeil"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-e5-no", "leg_id": base["l1"]}}).status_code == 200

    r_op = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_error_script", "args": {"leg_id": base["l1"], "preset": "custom", "rules": stop_rules}},
    )
    if r_op.status_code == 200:
        assert app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()["valid"] is False
    else:
        assert r_op.status_code in (400, 422)

    # 3. CLI draft leg error-script rejected
    c_cli, p_cli, o_cli, e_cli = run_nhctl(
        ["draft", "leg", "error-script", did, "--leg", base["l1"], "--preset", "custom", "--rules-json", '[{"on":"turn_limit","action":"stop"}]', "--json"]
    )
    if c_cli == 0:
        c_val, p_val, o_val, e_val = run_nhctl(["draft", "validate", did, "--json"])
        val_data = assert_cli_envelope(c_val, p_val, o_val, e_val)["data"]
        assert val_data["valid"] is False
    else:
        assert_cli_envelope(c_cli, p_cli, o_cli, e_cli, expected_ok=False, expected_exit=(2, 4))


def test_v048_t2_e5_lowering_ceiling_to_zero_with_turn_limit_stop_rejected(app_client, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E5Zero", l1_extra={"max_requests_per_turn": 5})
    assert app_client.patch(
        f"/api/legs/{base['l1']}",
        json={"error_script": {"preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}},
    ).status_code == 200

    for bad_val in (0, None):
        r = app_client.patch(f"/api/legs/{base['l1']}", json={"max_requests_per_turn": bad_val})
        assert r.status_code in (400, 422), f"Lowering ceiling to {bad_val!r} while turn_limit=stop must be rejected: {r.status_code} {r.text}"


def test_v048_t2_e5_invalid_turn_limit_actions_rejected(app_client, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E5BadAct", l1_extra={"max_requests_per_turn": 4})
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]

    for bad_tl in (
        [],
        [{"action": "retry", "times": 1}, {"action": "stop"}],
        [{"action": "cooldown_key", "seconds": 10}, {"action": "next_leg"}],
        [{"action": "mark_key_dead"}, {"action": "next_leg"}],
    ):
        r = app_client.post(
            f"/api/routing/drafts/{did}/ops",
            json={"tool": "set_error_script", "args": {"leg_id": base["l1"], "preset": "custom", "rules": {"turn_limit": bad_tl}}},
        )
        if r.status_code == 200:
            assert app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()["valid"] is False
        else:
            assert r.status_code in (400, 422), f"Expected rejection for {bad_tl}: {r.status_code} {r.text}"


def test_v048_t2_e5_omitting_turn_limit_in_custom_6_class_script_defaults_to_next_leg(app_client, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E5Compat6", l1_extra={"max_requests_per_turn": 3})
    legacy_6_rules = {
        "5xx": [{"action": "retry", "times": 1}, {"action": "next_leg"}],
        "429": [{"action": "next_leg"}],
        "timeout": [{"action": "next_leg"}],
        "stream_error": [{"action": "stop"}],
        "key_exhausted": [{"action": "next_leg"}],
        "4xx": [{"action": "stop"}],
    }
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-e5-6cls", "name": "E5Compat6"}),
            ("add_leg", {"template_id": "tpl-e5-6cls", "leg_id": base["l1"]}),
            ("add_leg", {"template_id": "tpl-e5-6cls", "leg_id": base["l2"]}),
            ("set_error_script", {"leg_id": base["l1"], "preset": "custom", "rules": legacy_6_rules}),
        ],
    )
    cli = seed_client_http(app_client, name="E5CompatCli", text_tool_template="tpl-e5-6cls")

    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-6cls", turn_id="t-1").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-e5compat6-k1"
    # 2nd request exceeds allow=1 -> omitted turn_limit defaults to next_leg -> Leg 2 (200)
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-6cls", turn_id="t-1").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-e5compat6-k2"


def test_v048_t2_e5_non_2xx_requests_do_not_consume_turn_limit_counter(app_client, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E5Non2xx", l1_extra={"max_requests_per_turn": 3})
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-e5-n2xx", "name": "E5Non2xx"}),
            ("add_leg", {"template_id": "tpl-e5-n2xx", "leg_id": base["l1"]}),
            ("set_error_script", {"leg_id": base["l1"], "preset": "custom", "rules": {"5xx": [{"action": "stop"}], "turn_limit": [{"action": "stop"}]}}),
        ],
    )
    cli = seed_client_http(app_client, name="E5Non2xxCli", text_tool_template="tpl-e5-n2xx")

    mock_upstream.script_responses("openai", [{"status_code": 500}, {"text": "counted-200"}])
    # Call 1 returns 500 (not 2xx -> does not consume slot)
    r1 = send_chat_proxy_http(app_client, cli["token"], session_id="s-n2xx", turn_id="t-1")
    assert r1.status_code >= 500

    # Call 2 succeeds with 200 (consumes the 1 allowed 2xx slot)
    r2 = send_chat_proxy_http(app_client, cli["token"], session_id="s-n2xx", turn_id="t-1")
    assert r2.status_code == 200, r2.text

    # Call 3 hits proactive limit -> 400
    r3 = send_chat_proxy_http(app_client, cli["token"], session_id="s-n2xx", turn_id="t-1")
    assert r3.status_code == 400, r3.text


def test_v048_t2_e5_sse_stream_request_hitting_turn_limit_stop_returns_400_json(app_client, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E5SseStop", l1_extra={"max_requests_per_turn": 3})
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-e5-ssestop", "name": "E5SseStop"}),
            ("add_leg", {"template_id": "tpl-e5-ssestop", "leg_id": base["l1"]}),
            ("add_leg", {"template_id": "tpl-e5-ssestop", "leg_id": base["l2"]}),
            ("set_error_script", {"leg_id": base["l1"], "preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}),
        ],
    )
    cli = seed_client_http(app_client, name="E5SseStopCli", text_tool_template="tpl-e5-ssestop")

    with app_client.stream(
        "POST",
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {cli['token']}", "X-Session-Id": "s-sse-400", "X-Turn-Id": "t-1"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "1"}], "stream": True},
    ) as r1:
        assert r1.status_code == 200
        _ = "".join(r1.iter_text())
    assert len(mock_upstream.requests) == 1

    r2 = send_chat_proxy_http(app_client, cli["token"], session_id="s-sse-400", turn_id="t-1", stream=True)
    assert r2.status_code == 400, r2.text
    assert "application/json" in r2.headers.get("content-type", "")
    assert len(mock_upstream.requests) == 1


# ===========================================================================
# E6 — Composable Sub-Chain Boundaries (6 tests)
# ===========================================================================


def test_v048_t2_e6_self_cycle_template_rejected(app_client, run_nhctl, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E6Self")
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]

    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-self", "name": "Self"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-self", "leg_id": base["l1"]}}).status_code == 200
    r_op = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "add_leg", "args": {"template_id": "tpl-self", "item": {"type": "template", "template_id": "tpl-self"}}},
    )
    if r_op.status_code == 200:
        assert app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()["valid"] is False
    else:
        assert r_op.status_code in (400, 422)

    # CLI check
    c_sub, p_sub, o_sub, e_sub = run_nhctl(["draft", "subchain", "add", did, "--template", "tpl-self", "--sub-template", "tpl-self", "--json"])
    if c_sub == 0:
        v_cli = assert_cli_envelope(*run_nhctl(["draft", "validate", did, "--json"]))["data"]
        assert v_cli["valid"] is False
    else:
        assert_cli_envelope(c_sub, p_sub, o_sub, e_sub, expected_ok=False, expected_exit=(2, 4))


def test_v048_t2_e6_two_node_and_three_node_cycles_rejected(app_client, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E6Cyc")
    ver = app_client.get("/api/routing/state").json()["version"]

    # 2-node cycle: A -> B -> A
    d2 = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    for tid in ("tpl-cyc-a", "tpl-cyc-b"):
        assert app_client.post(f"/api/routing/drafts/{d2}/ops", json={"tool": "create_template", "args": {"id": tid, "name": tid}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{d2}/ops", json={"tool": "set_attribute", "args": {"template_id": "tpl-cyc-a", "attr": "items", "value": [{"type": "leg", "leg_id": base["l1"]}, {"type": "template", "template_id": "tpl-cyc-b"}]}}).status_code == 200
    r2_op = app_client.post(f"/api/routing/drafts/{d2}/ops", json={"tool": "set_attribute", "args": {"template_id": "tpl-cyc-b", "attr": "items", "value": [{"type": "template", "template_id": "tpl-cyc-a"}]}})
    if r2_op.status_code == 200:
        assert app_client.post(f"/api/routing/drafts/{d2}/validate", json={}).json()["valid"] is False
        com2 = app_client.post(f"/api/routing/drafts/{d2}/commit", json={"base_version": ver, "draft_revision": r2_op.json()["draft_revision"], "summary": "bad 2cyc"})
        assert com2.status_code in (400, 409, 422)
    else:
        assert r2_op.status_code in (400, 422)

    # 3-node cycle: X -> Y -> Z -> X
    d3 = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    for tid in ("tpl-x", "tpl-y", "tpl-z"):
        assert app_client.post(f"/api/routing/drafts/{d3}/ops", json={"tool": "create_template", "args": {"id": tid, "name": tid}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{d3}/ops", json={"tool": "set_attribute", "args": {"template_id": "tpl-x", "attr": "items", "value": [{"type": "leg", "leg_id": base["l1"]}, {"type": "template", "template_id": "tpl-y"}]}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{d3}/ops", json={"tool": "set_attribute", "args": {"template_id": "tpl-y", "attr": "items", "value": [{"type": "template", "template_id": "tpl-z"}]}}).status_code == 200
    r3_op = app_client.post(f"/api/routing/drafts/{d3}/ops", json={"tool": "set_attribute", "args": {"template_id": "tpl-z", "attr": "items", "value": [{"type": "template", "template_id": "tpl-x"}]}})
    if r3_op.status_code == 200:
        assert app_client.post(f"/api/routing/drafts/{d3}/validate", json={}).json()["valid"] is False
        com3 = app_client.post(f"/api/routing/drafts/{d3}/commit", json={"base_version": ver, "draft_revision": r3_op.json()["draft_revision"], "summary": "bad 3cyc"})
        assert com3.status_code in (400, 409, 422)
    else:
        assert r3_op.status_code in (400, 422)


def test_v048_t2_e6_diamond_dag_same_subchain_referenced_twice_allowed(app_client, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E6Dia")
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-dia-leaf", "name": "DiaLeaf"}),
            ("add_leg", {"template_id": "tpl-dia-leaf", "leg_id": base["l1"]}),
            ("set_error_script", {"leg_id": base["l1"], "preset": "custom", "rules": [{"on": "5xx", "action": "next_leg"}]}),
            ("create_template", {"id": "tpl-dia-a", "name": "DiaA"}),
            ("set_attribute", {"template_id": "tpl-dia-a", "attr": "items", "value": [{"type": "template", "template_id": "tpl-dia-leaf"}]}),
            ("create_template", {"id": "tpl-dia-b", "name": "DiaB"}),
            ("set_attribute", {"template_id": "tpl-dia-b", "attr": "items", "value": [{"type": "template", "template_id": "tpl-dia-leaf"}, {"type": "leg", "leg_id": base["l2"]}]}),
            ("create_template", {"id": "tpl-dia-top", "name": "DiaTop"}),
            ("set_attribute", {"template_id": "tpl-dia-top", "attr": "items", "value": [{"type": "template", "template_id": "tpl-dia-a"}, {"type": "template", "template_id": "tpl-dia-b"}]}),
        ],
    )
    cli = seed_client_http(app_client, name="E6DiaCli", text_tool_template="tpl-dia-top")

    # Even if DiaA's Leaf and DiaB's Leaf both fail 500, Diamond DAG expands both occurrences before reaching L2
    mock_upstream.script_responses("openai", [{"status_code": 500}, {"status_code": 500}, {"text": "diamond-ok"}])
    resp = send_chat_proxy_http(app_client, cli["token"])
    assert resp.status_code == 200, resp.text
    assert resp.json()["choices"][0]["message"]["content"] == "diamond-ok"
    assert [r.org_key for r in mock_upstream.requests] == ["sk-e6dia-k1", "sk-e6dia-k1", "sk-e6dia-k2"]


def test_v048_t2_e6_unknown_sub_template_id_rejected(app_client, run_nhctl, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E6Unk")
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-unk-par", "name": "UnkPar"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-unk-par", "leg_id": base["l1"]}}).status_code == 200

    r = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "add_leg", "args": {"template_id": "tpl-unk-par", "item": {"type": "template", "template_id": "tpl-missing-999"}}},
    )
    if r.status_code == 200:
        assert app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()["valid"] is False
    else:
        assert r.status_code in (400, 404, 422)

    c_cli, p_cli, o_cli, e_cli = run_nhctl(["draft", "subchain", "add", did, "--template", "tpl-unk-par", "--sub-template", "tpl-missing-999", "--json"])
    if c_cli == 0:
        assert assert_cli_envelope(*run_nhctl(["draft", "validate", did, "--json"]))["data"]["valid"] is False
    else:
        assert_cli_envelope(c_cli, p_cli, o_cli, e_cli, expected_ok=False, expected_exit=(2, 3))


def test_v048_t2_e6_empty_subchain_template_rejected_on_validate(app_client, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E6Empty")
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]

    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-empty-sub", "name": "EmptySub"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-empty-par", "name": "EmptyPar"}}).status_code == 200
    assert app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_attribute", "args": {"template_id": "tpl-empty-par", "attr": "items", "value": [{"type": "template", "template_id": "tpl-empty-sub"}, {"type": "leg", "leg_id": base["l1"]}]}},
    ).status_code == 200
    val = app_client.post(f"/api/routing/drafts/{did}/validate", json={})
    assert val.status_code == 200 and val.json()["valid"] is False, val.text


def test_v048_t2_e6_subchain_shared_leg_and_failover_with_parent_leg(app_client, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E6Share")
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]

    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-sh-sub", "name": "ShSub"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-sh-sub", "leg_id": base["l1"]}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "set_error_script", "args": {"leg_id": base["l1"], "preset": "custom", "rules": [{"on": "5xx", "action": "next_leg"}]}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-sh-par", "name": "ShPar"}}).status_code == 200
    op_resp = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_attribute", "args": {"template_id": "tpl-sh-par", "attr": "items", "value": [{"type": "template", "template_id": "tpl-sh-sub"}, {"type": "leg", "leg_id": base["l2"]}]}},
    )
    assert op_resp.status_code == 200, op_resp.text
    op = op_resp.json()

    sim = app_client.post(
        f"/api/routing/drafts/{did}/simulate",
        json={"template_id": "tpl-sh-par", "request_type": "TEXT_TOOL", "simulated_failures": [{"leg_id": base["l1"], "error_class": "5xx"}]},
    ).json()
    assert sim["final_status"] == 200 and sim["leg_id"] == base["l2"]

    com_resp = app_client.post(f"/api/routing/drafts/{did}/commit", json={"base_version": ver, "draft_revision": op["draft_revision"], "summary": "share"})
    assert com_resp.status_code == 200, com_resp.text
    cli = seed_client_http(app_client, name="E6ShareCli", text_tool_template="tpl-sh-par")

    mock_upstream.script_responses("openai", [{"status_code": 500}, {"text": "parent-leg2-ok"}])
    resp = send_chat_proxy_http(app_client, cli["token"])
    assert resp.status_code == 200, resp.text
    assert [r.org_key for r in mock_upstream.requests] == ["sk-e6share-k1", "sk-e6share-k2"]


# ===========================================================================
# E7 — `turn_limit_scope` Boundaries (6 tests)
# ===========================================================================


def test_v048_t2_e7_invalid_turn_limit_scope_rejected_400_and_cli_exit2(app_client, run_nhctl, mock_upstream) -> None:
    base = _seed_2leg(app_client, mock_upstream, prefix="E7BadScope")

    assert app_client.post("/api/providers", json={"name": "BadSc", "prefix": "B", "base_url": mock_upstream.base_url, "turn_limit_scope": "global"}).status_code in (400, 422)
    assert app_client.patch(f"/api/providers/{base['p1']}", json={"turn_limit_scope": "global"}).status_code in (400, 422)
    assert app_client.patch(f"/api/legs/{base['l1']}", json={"turn_limit_scope": "weekly"}).status_code in (400, 422)
    assert app_client.patch(f"/api/keys/{base['k1']}", json={"turn_limit_scope": "hourly"}).status_code in (400, 422)

    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-bad-sc", "name": "BadSc"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-bad-sc", "leg_id": base["l1"]}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/simulate", json={"template_id": "tpl-bad-sc", "turn_limit_scope": "global"}).status_code in (400, 422)

    c1, p1, o1, e1 = run_nhctl(["provider", "update", base["p1"], "--turn-limit-scope", "global", "--json"])
    assert_cli_envelope(c1, p1, o1, e1, expected_ok=False, expected_exit=2)
    c2, p2, o2, e2 = run_nhctl(["key", "update", base["k1"], "--turn-limit-scope", "global", "--json"])
    assert_cli_envelope(c2, p2, o2, e2, expected_ok=False, expected_exit=2)


def test_v048_t2_e7_session_scope_ceiling_buffer_formula_boundaries(app_client, mock_upstream) -> None:
    expected = {1: 1, 2: 1, 3: 1, 105: 103}
    for m_val, allow_val in expected.items():
        r_p = seed_provider_http(
            app_client,
            name=f"BufP-{m_val}",
            prefix="B",
            base_url=mock_upstream.base_url,
            max_requests_per_turn=m_val,
            turn_limit_scope="session",
        )
        assert r_p["allow_requests_per_turn"] == allow_val, f"M={m_val} expected allow={allow_val}, got {r_p}"

    # Verify M=105 -> allow=103 boundary in simulator
    p105 = extract_id(seed_provider_http(app_client, name="Sim105P", prefix="S", base_url=mock_upstream.base_url, max_requests_per_turn=105, turn_limit_scope="session"), "provider")
    p_bak = extract_id(seed_provider_http(app_client, name="Sim105Bak", prefix="K", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p105, leg_id="L-105", model_id="gpt-5"), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p_bak, leg_id="L-105-Bak", model_id="gpt-5-mini"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-sim105-l1")
    seed_key_http(app_client, leg_id=l2, secret="sk-sim105-l2")
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-105", "name": "T105"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-105", "leg_id": l1}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-105", "leg_id": l2}}).status_code == 200

    sim_ok = app_client.post(f"/api/routing/drafts/{did}/simulate", json={"template_id": "tpl-105", "turn_request_count": 102, "turn_limit_scope": "session"}).json()
    assert sim_ok["leg_id"] == l1
    sim_over = app_client.post(f"/api/routing/drafts/{did}/simulate", json={"template_id": "tpl-105", "turn_request_count": 103, "turn_limit_scope": "session"}).json()
    assert sim_over["leg_id"] == l2


def test_v048_t2_e7_session_scope_concurrent_requests_respect_ceiling(live_daemon, mock_upstream) -> None:
    base_url, _port = live_daemon
    with httpx.Client(base_url=base_url, headers={"Origin": base_url}, trust_env=False, timeout=15.0) as client:
        p1 = extract_id(seed_provider_http(client, name="ConcP1", prefix="A", base_url=mock_upstream.base_url), "provider")
        l1 = extract_id(seed_leg_http(client, provider_id=p1, leg_id="Conc-L1", model_id="gpt-5", max_requests_per_turn=4, turn_limit_scope="session"), "leg")
        seed_key_http(client, leg_id=l1, secret="sk-conc-1111")
        commit_routing_ops_http(
            client,
            ops=[
                ("create_template", {"id": "tpl-conc-sess", "name": "ConcSess"}),
                ("add_leg", {"template_id": "tpl-conc-sess", "leg_id": l1}),
                ("set_error_script", {"leg_id": l1, "preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}),
            ],
        )
        cli = seed_client_http(client, name="ConcSessCli", text_tool_template="tpl-conc-sess")
        tok = cli["token"]

    mock_upstream.set_default("openai", delay_ms=25, text="conc-ok")

    def _fire(session_id: str, idx: int) -> int:
        with httpx.Client(base_url=base_url, trust_env=False, timeout=15.0) as hc:
            r = hc.post(
                "/v1/chat/completions",
                headers={"Authorization": f"Bearer {tok}", "X-Session-Id": session_id, "X-Turn-Id": f"t-{idx}"},
                json={"model": "gpt-5", "messages": [{"role": "user", "content": f"ping {idx}"}], "stream": False},
            )
            return r.status_code

    # 1. Concurrent burst from 0 on sess-conc-burst: post-2xx counting (no pessimistic lock, buffer M-2)
    #    must complete cleanly without 5xx/exceptions, and subsequent requests must be blocked (400).
    with ThreadPoolExecutor(max_workers=4) as pool:
        burst_statuses = list(pool.map(lambda i: _fire("sess-conc-burst", i), range(4)))
    assert all(st in (200, 400) for st in burst_statuses), f"Unexpected status in concurrent burst: {burst_statuses}"
    assert burst_statuses.count(200) >= 2, f"Expected at least allow=2 successes in burst: {burst_statuses}"
    before_follow = len(mock_upstream.requests)
    assert _fire("sess-conc-burst", 99) == 400
    assert len(mock_upstream.requests) == before_follow

    # 2. Seed 2 sequential 200 requests on sess-conc-1 (reaching allow=2), then fire 4 concurrent requests:
    #    all 4 MUST return 400 with 0 extra upstream calls.
    assert _fire("sess-conc-1", 0) == 200
    assert _fire("sess-conc-1", 1) == 200
    at_allow_count = len(mock_upstream.requests)
    assert at_allow_count == before_follow + 2

    with ThreadPoolExecutor(max_workers=4) as pool:
        blocked_statuses = list(pool.map(lambda i: _fire("sess-conc-1", i + 10), range(4)))
    assert blocked_statuses == [400, 400, 400, 400], f"Concurrent requests at allow=2 must all return 400: {blocked_statuses}"
    assert len(mock_upstream.requests) == at_allow_count

    # 3. Clean new session still succeeds (200)
    assert _fire("sess-conc-fresh", 0) == 200
    assert len(mock_upstream.requests) == at_allow_count + 1


def test_v048_t2_e7_mixed_scopes_provider_turn_and_credential_session(app_client, mock_upstream) -> None:
    p1 = extract_id(
        seed_provider_http(app_client, name="MixScopeP1", prefix="A", base_url=mock_upstream.base_url, max_requests_per_turn=5, turn_limit_scope="turn"),  # allow=3 per turn
        "provider",
    )
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="Mix-L1", model_id="gpt-5"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-mix-k1", label="K1", sort_order=1, max_requests_per_turn=4, turn_limit_scope="session")  # allow=2 per session
    seed_key_http(app_client, leg_id=l1, secret="sk-mix-k2", label="K2", sort_order=2, max_requests_per_turn=4, turn_limit_scope="turn")  # allow=2 per turn
    commit_routing_ops_http(app_client, ops=[("create_template", {"id": "tpl-mix-sc", "name": "MixSc"}), ("add_leg", {"template_id": "tpl-mix-sc", "leg_id": l1})])
    cli = seed_client_http(app_client, name="MixScCli", text_tool_template="tpl-mix-sc")

    # Turn 1: K1 x2 (hits K1 session allow=2)
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-mix", turn_id="t-1").status_code == 200
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-mix", turn_id="t-1").status_code == 200
    assert [r.org_key for r in mock_upstream.requests] == ["sk-mix-k1", "sk-mix-k1"]

    # Turn 2 same session: K1 still exhausted (session scope!), rotates to K2 while provider turn counter reset
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-mix", turn_id="t-2").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-mix-k2"


def test_v048_t2_e7_missing_x_session_id_uses_fingerprint_for_session_scope(app_client, mock_upstream) -> None:
    base = _seed_2leg(
        app_client,
        mock_upstream,
        prefix="E7Fp",
        l1_extra={"max_requests_per_turn": 3, "turn_limit_scope": "session"},  # allow = 1
    )
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-e7-fp", "name": "E7Fp"}),
            ("add_leg", {"template_id": "tpl-e7-fp", "leg_id": base["l1"]}),
            ("add_leg", {"template_id": "tpl-e7-fp", "leg_id": base["l2"]}),
        ],
    )
    cli = seed_client_http(app_client, name="E7FpCli", text_tool_template="tpl-e7-fp")

    # Turn 1: omit X-Session-Id, use fixed system+user prefix -> fingerprint session
    r1 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {cli['token']}", "X-Turn-Id": "t-fp-1"},
        json={
            "model": "gpt-5",
            "messages": [{"role": "system", "content": "FP-Session-Sys"}, {"role": "user", "content": "Initial prompt"}],
            "stream": False,
        },
    )
    assert r1.status_code == 200, r1.text
    assert mock_upstream.last_request("openai").org_key == "sk-e7fp-k1"

    # Turn 2: same conversation prefix -> same fingerprint session -> skips L1 to L2
    r2 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {cli['token']}", "X-Turn-Id": "t-fp-2"},
        json={
            "model": "gpt-5",
            "messages": [
                {"role": "system", "content": "FP-Session-Sys"},
                {"role": "user", "content": "Initial prompt"},
                {"role": "assistant", "content": "ok"},
                {"role": "user", "content": "Follow-up prompt"},
            ],
            "stream": False,
        },
    )
    assert r2.status_code == 200, r2.text
    assert mock_upstream.last_request("openai").org_key == "sk-e7fp-k2"


def test_v048_t2_e7_switching_scope_turn_to_session_via_patch_applies_immediately(app_client, mock_upstream) -> None:
    base = _seed_2leg(
        app_client,
        mock_upstream,
        prefix="E7Switch",
        l1_extra={"max_requests_per_turn": 4, "turn_limit_scope": "turn"},  # allow = 2
    )
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-e7-sw", "name": "E7Sw"}),
            ("add_leg", {"template_id": "tpl-e7-sw", "leg_id": base["l1"]}),
            ("add_leg", {"template_id": "tpl-e7-sw", "leg_id": base["l2"]}),
        ],
    )
    cli = seed_client_http(app_client, name="E7SwCli", text_tool_template="tpl-e7-sw")

    # 2 successful calls in t-1 under "turn" scope
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-sw", turn_id="t-1").status_code == 200
    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-sw", turn_id="t-1").status_code == 200
    assert [r.org_key for r in mock_upstream.requests] == ["sk-e7switch-k1", "sk-e7switch-k1"]

    # Switch L1 to "session" scope via PATCH
    assert app_client.patch(f"/api/legs/{base['l1']}", json={"turn_limit_scope": "session"}).status_code == 200

    # New turn_id t-2 in same session now sees historical 2xx count == 2 -> immediately skips to L2
    r3 = send_chat_proxy_http(app_client, cli["token"], session_id="s-sw", turn_id="t-2")
    assert r3.status_code == 200, r3.text
    assert mock_upstream.last_request("openai").org_key == "sk-e7switch-k2"
