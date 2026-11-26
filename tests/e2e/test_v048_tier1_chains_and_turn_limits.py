"""Tier 1 Opaque-Box E2E Tests (v0.4.8): Chain Hooks, Per-Leg Turn Limits, Sub-Chains & Session Scopes.

Covers:
- E4: Chain Hook Nodes (`override_ua`, `set_headers`) in templates (6 tests)
- E5: Per-Leg `error_script` `turn_limit` (`next_leg` vs `stop`) & Strict Ceiling Validation (6 tests)
- E6: Composable Sub-Chains & Recursive Expansion (6 tests)
- E7: `turn_limit_scope` (`turn` vs `session`) & SQLite Hydration (6 tests)
"""
from __future__ import annotations

import json
import time
from typing import Any

import httpx

from tests.e2e.conftest import (
    assert_cli_envelope,
    commit_routing_ops_http,
    extract_id,
    open_live_daemon_process,
    reload_app_snapshot,
    seed_client_http,
    seed_key_http,
    seed_leg_http,
    seed_provider_http,
    send_chat_proxy_http,
)


def _get_template_from_state(client: Any, template_id: str) -> dict[str, Any]:
    st = client.get("/api/routing/state")
    assert st.status_code == 200, st.text
    tpl = next((t for t in st.json()["templates"] if t["id"] == template_id), None)
    assert tpl is not None, f"Template {template_id!r} not found in routing state"
    return tpl


def _get_key_from_catalog(client: Any, leg_id: str, cred_id: str) -> dict[str, Any]:
    cat = client.get("/api/routing/catalog")
    assert cat.status_code == 200, cat.text
    leg = next(lg for lg in cat.json()["legs"] if lg["id"] == leg_id)
    return next(c for c in leg["credentials"] if c["id"] == cred_id)


def _seed_2leg_base(
    app_client: Any,
    mock_upstream: Any,
    *,
    prefix: str,
    p1_extra: dict[str, Any] | None = None,
    p2_extra: dict[str, Any] | None = None,
    l1_extra: dict[str, Any] | None = None,
    l2_extra: dict[str, Any] | None = None,
    k1_extra: dict[str, Any] | None = None,
    k2_extra: dict[str, Any] | None = None,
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
        seed_leg_http(app_client, provider_id=p1, leg_id=f"{prefix}-L1", model_id="gpt-5", name=f"{prefix}-L1", **(l1_extra or {})),
        "leg",
    )
    l2 = extract_id(
        seed_leg_http(app_client, provider_id=p2, leg_id=f"{prefix}-L2", model_id="gpt-5-mini", name=f"{prefix}-L2", **(l2_extra or {})),
        "leg",
    )
    k1 = extract_id(
        seed_key_http(app_client, leg_id=l1, secret=f"sk-{prefix.lower()}-l1-1111", label="K1", **(k1_extra or {})),
        "credential",
        "key",
    )
    k2 = extract_id(
        seed_key_http(app_client, leg_id=l2, secret=f"sk-{prefix.lower()}-l2-2222", label="K2", **(k2_extra or {})),
        "credential",
        "key",
    )
    return {"p1": p1, "p2": p2, "l1": l1, "l2": l2, "k1": k1, "k2": k2}


# ===========================================================================
# E4 — Chain Hook Nodes (`override_ua`, `set_headers`) (6 tests)
# ===========================================================================


def test_v048_t1_e4_hook_at_chain_start_overrides_provider_ua_and_headers(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(
        app_client,
        mock_upstream,
        prefix="E4Start",
        p1_extra={
            "extra": {
                "ua_mode": "override",
                "user_agent": "ProvDefault/1.0",
                "extra_headers": {"X-Shared": "from-provider", "X-Prov-Only": "keep-me"},
            }
        },
    )
    tpl_id = "tpl-e4-start"
    items = [
        {
            "type": "hook",
            "hook_type": "override_ua",
            "id": "hk-start",
            "ua_mode": "override",
            "user_agent": "HookStart/2.0",
            "headers": {"X-Shared": "from-hook", "X-Hook-Only": "added"},
        },
        {"type": "leg", "leg_id": base["l1"]},
    ]
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": tpl_id, "name": "E4StartTpl"}),
            ("set_attribute", {"template_id": tpl_id, "attr": "items", "value": items}),
        ],
    )
    cli = seed_client_http(app_client, name="E4StartCli", text_tool_template=tpl_id)

    resp = send_chat_proxy_http(app_client, cli["token"], user_agent="Cursor/0.1")
    assert resp.status_code == 200, resp.text
    req = mock_upstream.last_request("openai")
    assert req is not None
    assert req.headers_lower.get("user-agent") == "HookStart/2.0"
    assert req.headers_lower.get("x-shared") == "from-hook"
    assert req.headers_lower.get("x-hook-only") == "added"
    assert req.headers_lower.get("x-prov-only") == "keep-me"


def test_v048_t1_e4_hook_in_middle_only_affects_subsequent_legs(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(
        app_client,
        mock_upstream,
        prefix="E4Mid",
        p1_extra={"extra": {"ua_mode": "override", "user_agent": "Prov1UA/1.0"}},
        p2_extra={"extra": {"ua_mode": "override", "user_agent": "Prov2UA/1.0"}},
    )
    tpl_id = "tpl-e4-mid"
    items = [
        {"type": "leg", "leg_id": base["l1"]},
        {
            "type": "hook",
            "hook_type": "set_headers",
            "id": "hk-mid",
            "ua_mode": "override",
            "user_agent": "HookMid/2.0",
            "headers": {"X-Mid-Injected": "yes"},
        },
        {"type": "leg", "leg_id": base["l2"]},
    ]
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": tpl_id, "name": "E4MidTpl"}),
            ("set_attribute", {"template_id": tpl_id, "attr": "items", "value": items}),
            ("set_error_script", {"leg_id": base["l1"], "preset": "custom", "rules": [{"on": "5xx", "action": "next_leg"}]}),
        ],
    )
    cli = seed_client_http(app_client, name="E4MidCli", text_tool_template=tpl_id)

    mock_upstream.script_responses("openai", [{"status_code": 500}, {"text": "leg2-after-hook"}])
    resp = send_chat_proxy_http(app_client, cli["token"])
    assert resp.status_code == 200, resp.text
    assert len(mock_upstream.requests) == 2

    req1, req2 = mock_upstream.requests[0], mock_upstream.requests[1]
    assert req1.headers_lower.get("user-agent") == "Prov1UA/1.0"
    assert "x-mid-injected" not in req1.headers_lower

    assert req2.headers_lower.get("user-agent") == "HookMid/2.0"
    assert req2.headers_lower.get("x-mid-injected") == "yes"


def test_v048_t1_e4_later_hook_overrides_earlier_hook_on_same_chain(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(
        app_client,
        mock_upstream,
        prefix="E4Chain",
        p1_extra={"extra": {"ua_mode": "passthrough"}},
    )
    tpl_id = "tpl-e4-chain"
    items = [
        {
            "type": "hook",
            "hook_type": "override_ua",
            "id": "hk-1",
            "ua_mode": "override",
            "user_agent": "HookOne/1.0",
            "headers": {"X-Collide": "one", "X-Keep-From-One": "yes"},
        },
        {
            "type": "hook",
            "hook_type": "override_ua",
            "id": "hk-2",
            "ua_mode": "override",
            "user_agent": "HookTwo/2.0",
            "headers": {"X-Collide": "two", "X-From-Two": "yes"},
        },
        {"type": "leg", "leg_id": base["l1"]},
    ]
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": tpl_id, "name": "E4ChainTpl"}),
            ("set_attribute", {"template_id": tpl_id, "attr": "items", "value": items}),
        ],
    )
    cli = seed_client_http(app_client, name="E4ChainCli", text_tool_template=tpl_id)

    resp = send_chat_proxy_http(app_client, cli["token"])
    assert resp.status_code == 200, resp.text
    req = mock_upstream.last_request("openai")
    assert req is not None
    assert req.headers_lower.get("user-agent") == "HookTwo/2.0"
    assert req.headers_lower.get("x-collide") == "two"
    assert req.headers_lower.get("x-keep-from-one") == "yes"
    assert req.headers_lower.get("x-from-two") == "yes"


def test_v048_t1_e4_hook_crud_reorder_and_persistence_in_draft_and_state(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(app_client, mock_upstream, prefix="E4Crud")
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]

    tid = "tpl-e4-crud"
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": tid, "name": "E4CrudTpl"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": base["l1"]}}).status_code == 200
    # Add hook at pos 0 via add_leg item extension
    add_hk = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={
            "tool": "add_leg",
            "args": {
                "template_id": tid,
                "pos": 0,
                "item": {"type": "hook", "hook_type": "override_ua", "id": "hk-crud", "ua_mode": "override", "user_agent": "CrudUA/1.0", "headers": {"X-Crud": "1"}},
            },
        },
    )
    assert add_hk.status_code == 200, add_hk.text

    # Reorder & update hook via set_attribute items
    updated_items = [
        {"type": "leg", "leg_id": base["l1"]},
        {"type": "hook", "hook_type": "set_headers", "id": "hk-crud", "headers": {"X-Crud": "2"}},
        {"type": "leg", "leg_id": base["l2"]},
    ]
    upd_op = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_attribute", "args": {"template_id": tid, "attr": "items", "value": updated_items}},
    )
    assert upd_op.status_code == 200, upd_op.text
    rev = upd_op.json()["draft_revision"]

    diff = app_client.get(f"/api/routing/drafts/{did}/diff")
    assert diff.status_code == 200 and diff.json()["changes_count"] >= 1
    assert app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()["valid"] is True
    com = app_client.post(f"/api/routing/drafts/{did}/commit", json={"base_version": ver, "draft_revision": rev, "summary": "Persist hook"})
    assert com.status_code == 200, com.text

    tpl = _get_template_from_state(app_client, tid)
    items = tpl.get("items") or []
    assert [it["type"] for it in items] == ["leg", "hook", "leg"]
    assert items[1]["headers"]["X-Crud"] == "2"
    assert tpl["leg_ids"] == [base["l1"], base["l2"]]


def test_v048_t1_e4_cli_draft_hook_add_update_move_remove_and_commit(app_client, isolated_env, run_nhctl, mock_upstream) -> None:
    _seed_2leg_base(app_client, mock_upstream, prefix="E4Cli")
    v0 = assert_cli_envelope(*run_nhctl(["state", "show", "--json"]))["data"]["version"]
    did = assert_cli_envelope(*run_nhctl(["draft", "create", "--base-version", str(v0), "--json"]))["data"]["draft_id"]

    assert_cli_envelope(*run_nhctl(["draft", "template", "create", did, "--id", "tpl-e4-cli", "--name", "E4CliTpl", "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "leg", "add", did, "--template", "tpl-e4-cli", "--leg", "E4Cli-L1", "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "leg", "add", did, "--template", "tpl-e4-cli", "--leg", "E4Cli-L2", "--json"]))

    assert_cli_envelope(
        *run_nhctl(
            [
                "draft",
                "hook",
                "add",
                did,
                "--template",
                "tpl-e4-cli",
                "--id",
                "hk-cli-1",
                "--hook-type",
                "override_ua",
                "--ua-mode",
                "override",
                "--user-agent",
                "CliHook/1.0",
                "--headers-json",
                '{"X-Cli-Hook":"a"}',
                "--pos",
                "0",
                "--json",
            ]
        )
    )
    assert_cli_envelope(
        *run_nhctl(
            [
                "draft",
                "hook",
                "add",
                did,
                "--template",
                "tpl-e4-cli",
                "--id",
                "hk-cli-temp",
                "--hook-type",
                "set_headers",
                "--headers-json",
                '{"X-Temp":"1"}',
                "--json",
            ]
        )
    )
    assert_cli_envelope(
        *run_nhctl(
            [
                "draft",
                "hook",
                "update",
                did,
                "--template",
                "tpl-e4-cli",
                "--id",
                "hk-cli-1",
                "--user-agent",
                "CliHook/2.0",
                "--headers-json",
                '{"X-Cli-Hook":"b"}',
                "--json",
            ]
        )
    )
    assert_cli_envelope(*run_nhctl(["draft", "hook", "move", did, "--template", "tpl-e4-cli", "--id", "hk-cli-1", "--pos", "1", "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "hook", "remove", did, "--template", "tpl-e4-cli", "--id", "hk-cli-temp", "--json"]))

    val = assert_cli_envelope(*run_nhctl(["draft", "validate", did, "--json"]))["data"]
    assert val["valid"] is True
    assert_cli_envelope(*run_nhctl(["draft", "commit", did, "--base-version", str(v0), "--summary", "CLI hook lifecycle", "--json"]))

    st = assert_cli_envelope(*run_nhctl(["state", "show", "--template", "tpl-e4-cli", "--json"]))["data"]
    tpl = next(t for t in st["templates"] if t["id"] == "tpl-e4-cli")
    items = tpl.get("items") or []
    assert [it["type"] for it in items] == ["leg", "hook", "leg"]
    assert items[1]["user_agent"] == "CliHook/2.0"

    reload_app_snapshot(app_client, isolated_env)
    assert any(it["type"] == "hook" for it in (_get_template_from_state(app_client, "tpl-e4-cli").get("items") or []))


def test_v048_t1_e4_simulate_reports_hook_steps_and_effective_ua_headers(app_client, run_nhctl, mock_upstream) -> None:
    base = _seed_2leg_base(
        app_client,
        mock_upstream,
        prefix="E4Sim",
        p1_extra={"extra": {"ua_mode": "passthrough", "user_agent": "ProvUA/1.0"}},
    )
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    tid = "tpl-e4-sim"
    items = [
        {"type": "hook", "hook_type": "override_ua", "id": "hk-sim", "ua_mode": "override", "user_agent": "SimHookUA/3.0", "headers": {"X-Sim": "ok"}},
        {"type": "leg", "leg_id": base["l1"]},
    ]
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": tid, "name": "E4SimTpl"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "set_attribute", "args": {"template_id": tid, "attr": "items", "value": items}}).status_code == 200

    sim_http = app_client.post(f"/api/routing/drafts/{did}/simulate", json={"template_id": tid, "request_type": "TEXT_TOOL"})
    assert sim_http.status_code == 200, sim_http.text
    sj = sim_http.json()
    assert sj["final_status"] == 200
    assert sj["leg_id"] == base["l1"]
    assert sj.get("steps"), sj
    assert base["l1"] in str(sj.get("path_summary") or ""), sj
    sim_blob = json.dumps(sj)
    assert "SimHookUA/3.0" in sim_blob or "hk-sim" in sim_blob, sj

    c_sim, p_sim, o_sim, e_sim = run_nhctl(["draft", "simulate", did, "--template", tid, "--type", "TEXT_TOOL", "--json"])
    cli_sim = assert_cli_envelope(c_sim, p_sim, o_sim, e_sim)["data"]
    assert cli_sim["final_status"] == 200
    assert cli_sim["leg_id"] == base["l1"]
    assert cli_sim.get("steps"), cli_sim
    assert base["l1"] in str(cli_sim.get("path_summary") or ""), cli_sim
    assert cli_sim.get("path_summary") == sj.get("path_summary"), cli_sim
    cli_blob = json.dumps(cli_sim)
    assert "SimHookUA/3.0" in cli_blob or "hk-sim" in cli_blob, cli_sim


# ===========================================================================
# E5 — Per-Leg `error_script` `turn_limit` & Strict Ceiling Rule (6 tests)
# ===========================================================================


def test_v048_t1_e5_turn_limit_default_next_leg_fails_over_proactive_and_reactive(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(
        app_client,
        mock_upstream,
        prefix="E5Def",
        l1_extra={"max_requests_per_turn": 3},  # allow = max(1, 3-2) = 1
    )
    tpl_id = "tpl-e5-def"
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": tpl_id, "name": "E5DefTpl"}),
            ("add_leg", {"template_id": tpl_id, "leg_id": base["l1"]}),
            ("add_leg", {"template_id": tpl_id, "leg_id": base["l2"]}),
        ],
    )
    cli = seed_client_http(app_client, name="E5DefCli", text_tool_template=tpl_id)

    # Req 1 -> Leg 1 (200)
    r1 = send_chat_proxy_http(app_client, cli["token"], session_id="s-e5-def", turn_id="t-1")
    assert r1.status_code == 200, r1.text
    assert mock_upstream.last_request("openai").org_key == f"sk-e5def-l1-1111"

    # Req 2 same turn -> proactive turn_limit defaults to next_leg -> Leg 2 (200)
    r2 = send_chat_proxy_http(app_client, cli["token"], session_id="s-e5-def", turn_id="t-1")
    assert r2.status_code == 200, r2.text
    assert mock_upstream.last_request("openai").org_key == f"sk-e5def-l2-2222"
    assert _get_key_from_catalog(app_client, base["l1"], base["k1"])["status"] == "active"

    # Req 3 new turn -> upstream returns reactive turn_limit -> failover to Leg 2 (200), key stays active
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 400, "json_body": {"error": {"message": "Exceeded maximum number of turns for prompt"}}},
            {"text": "reactive-failover-ok"},
        ],
    )
    r3 = send_chat_proxy_http(app_client, cli["token"], session_id="s-e5-def", turn_id="t-2")
    assert r3.status_code == 200, r3.text
    assert mock_upstream.last_request("openai").org_key == f"sk-e5def-l2-2222"
    assert _get_key_from_catalog(app_client, base["l1"], base["k1"])["status"] == "active"


def test_v048_t1_e5_per_leg_turn_limit_stop_returns_400_proactive_when_leg_ceiling_set(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(
        app_client,
        mock_upstream,
        prefix="E5StopPro",
        l1_extra={"max_requests_per_turn": 3},
    )
    tpl_id = "tpl-e5-stop-pro"
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": tpl_id, "name": "E5StopProTpl"}),
            ("add_leg", {"template_id": tpl_id, "leg_id": base["l1"]}),
            ("add_leg", {"template_id": tpl_id, "leg_id": base["l2"]}),
            ("set_error_script", {"leg_id": base["l1"], "preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}),
        ],
    )
    cli = seed_client_http(app_client, name="E5StopProCli", text_tool_template=tpl_id)

    r1 = send_chat_proxy_http(app_client, cli["token"], session_id="s-e5-pro", turn_id="t-1")
    assert r1.status_code == 200, r1.text
    assert len(mock_upstream.requests) == 1

    # Exceeds allow=1 -> per-leg error_script stop returns HTTP 400 without calling Leg 2
    r2 = send_chat_proxy_http(app_client, cli["token"], session_id="s-e5-pro", turn_id="t-1")
    assert r2.status_code == 400, f"Expected 400 on turn_limit stop, got {r2.status_code} {r2.text}"
    assert len(mock_upstream.requests) == 1, "Leg 2 must NOT be called when turn_limit action is stop"

    # New turn resets counter and succeeds on Leg 1
    r3 = send_chat_proxy_http(app_client, cli["token"], session_id="s-e5-pro", turn_id="t-2")
    assert r3.status_code == 200, r3.text
    assert len(mock_upstream.requests) == 2


def test_v048_t1_e5_per_leg_turn_limit_stop_returns_400_reactive_with_provider_or_cred_ceiling(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(
        app_client,
        mock_upstream,
        prefix="E5StopRe",
        p1_extra={"max_requests_per_turn": 10},  # provider-level ceiling enables turn_limit stop
    )
    tpl_id = "tpl-e5-stop-re"
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": tpl_id, "name": "E5StopReTpl"}),
            ("add_leg", {"template_id": tpl_id, "leg_id": base["l1"]}),
            ("add_leg", {"template_id": tpl_id, "leg_id": base["l2"]}),
            ("set_error_script", {"leg_id": base["l1"], "preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}),
        ],
    )
    cli = seed_client_http(app_client, name="E5StopReCli", text_tool_template=tpl_id)

    mock_upstream.enqueue("openai", {"status_code": 400, "json_body": {"error": {"message": "session_turn_limit_exceeded"}}})
    r1 = send_chat_proxy_http(app_client, cli["token"], session_id="s-e5-re", turn_id="t-1")
    assert r1.status_code == 400, f"Expected immediate 400, got {r1.status_code} {r1.text}"
    assert len(mock_upstream.requests) == 1

    # Second call in same turn hits proactive gate -> 0 upstream calls -> HTTP 400
    r2 = send_chat_proxy_http(app_client, cli["token"], session_id="s-e5-re", turn_id="t-1")
    assert r2.status_code == 400, r2.text
    assert len(mock_upstream.requests) == 1


def test_v048_t1_e5_strict_ceiling_validation_allows_stop_for_leg_provider_or_cred_ceiling(app_client, mock_upstream) -> None:
    p_no = extract_id(seed_provider_http(app_client, name="E5NoCeilP", prefix="N", base_url=mock_upstream.base_url), "provider")
    p_yes = extract_id(seed_provider_http(app_client, name="E5YesCeilP", prefix="Y", base_url=mock_upstream.base_url, max_requests_per_turn=4), "provider")

    l_leg_ceil = extract_id(seed_leg_http(app_client, provider_id=p_no, leg_id="E5-LegC", model_id="gpt-5", max_requests_per_turn=3), "leg")
    l_prov_ceil = extract_id(seed_leg_http(app_client, provider_id=p_yes, leg_id="E5-ProvC", model_id="gpt-5"), "leg")
    l_cred_ceil = extract_id(seed_leg_http(app_client, provider_id=p_no, leg_id="E5-CredC", model_id="gpt-5"), "leg")
    seed_key_http(app_client, leg_id=l_cred_ceil, secret="sk-cred-ceil-1", max_requests_per_turn=5)

    stop_rules = {"turn_limit": [{"action": "stop"}]}

    # Direct REST PATCH /api/legs/{id} succeeds for all 3 ceiling locations
    for lid in (l_leg_ceil, l_prov_ceil, l_cred_ceil):
        r_patch = app_client.patch(f"/api/legs/{lid}", json={"error_script": {"preset": "custom", "rules": stop_rules}})
        assert r_patch.status_code == 200, f"Expected 200 for {lid}: {r_patch.status_code} {r_patch.text}"

    # Draft ops set_error_script + validate succeeds for all 3
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-e5-valid", "name": "E5Valid"}}).status_code == 200
    for lid in (l_leg_ceil, l_prov_ceil, l_cred_ceil):
        assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-e5-valid", "leg_id": lid}}).status_code == 200
        r_es = app_client.post(
            f"/api/routing/drafts/{did}/ops",
            json={"tool": "set_error_script", "args": {"leg_id": lid, "preset": "custom", "rules": stop_rules}},
        )
        assert r_es.status_code == 200, r_es.text
    val = app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()
    assert val["valid"] is True, val


def test_v048_t1_e5_simulator_respects_per_leg_turn_limit_stop_vs_next_leg(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(
        app_client,
        mock_upstream,
        prefix="E5Sim",
        l1_extra={"max_requests_per_turn": 3},  # allow=1
    )
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    tid = "tpl-e5-sim"
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": tid, "name": "E5SimTpl"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": base["l1"]}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": base["l2"]}}).status_code == 200

    # Default (next_leg): turn_request_count=2 skips L1 -> selects L2 (200)
    sim_next = app_client.post(
        f"/api/routing/drafts/{did}/simulate",
        json={"template_id": tid, "request_type": "TEXT_TOOL", "turn_request_count": 2},
    )
    assert sim_next.status_code == 200, sim_next.text
    assert sim_next.json()["final_status"] == 200
    assert sim_next.json()["leg_id"] == base["l2"]

    # Switch L1 turn_limit -> stop: turn_request_count=2 returns final_status == 400
    assert app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_error_script", "args": {"leg_id": base["l1"], "preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}},
    ).status_code == 200
    sim_stop = app_client.post(
        f"/api/routing/drafts/{did}/simulate",
        json={"template_id": tid, "request_type": "TEXT_TOOL", "turn_request_count": 2},
    )
    assert sim_stop.status_code == 200, sim_stop.text
    assert sim_stop.json()["final_status"] == 400, sim_stop.json()


def test_v048_t1_e5_cli_error_script_turn_limit_stop_and_legacy_template_col_harmless(app_client, isolated_env, run_nhctl, mock_upstream) -> None:
    base = _seed_2leg_base(app_client, mock_upstream, prefix="E5Cli", l1_extra={"max_requests_per_turn": 3})
    v0 = assert_cli_envelope(*run_nhctl(["state", "show", "--json"]))["data"]["version"]
    did = assert_cli_envelope(*run_nhctl(["draft", "create", "--base-version", str(v0), "--json"]))["data"]["draft_id"]

    assert_cli_envelope(*run_nhctl(["draft", "template", "create", did, "--id", "tpl-e5-cli", "--name", "E5CliTpl", "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "leg", "add", did, "--template", "tpl-e5-cli", "--leg", base["l1"], "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "leg", "add", did, "--template", "tpl-e5-cli", "--leg", base["l2"], "--json"]))
    assert_cli_envelope(
        *run_nhctl(
            [
                "draft",
                "leg",
                "error-script",
                did,
                "--leg",
                base["l1"],
                "--preset",
                "custom",
                "--rules-json",
                '[{"on":"turn_limit","action":"stop"}]',
                "--json",
            ]
        )
    )
    assert_cli_envelope(*run_nhctl(["draft", "validate", did, "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "commit", did, "--base-version", str(v0), "--summary", "CLI turn_limit stop", "--json"]))

    reload_app_snapshot(app_client, isolated_env)
    cli = seed_client_http(app_client, name="E5CliBot", text_tool_template="tpl-e5-cli")

    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-e5-cli", turn_id="t-1").status_code == 200
    r2 = send_chat_proxy_http(app_client, cli["token"], session_id="s-e5-cli", turn_id="t-1")
    assert r2.status_code == 400, f"Per-leg turn_limit stop must return 400 even when template column is default 0: {r2.status_code} {r2.text}"


# ===========================================================================
# E6 — Composable Sub-Chains (6 tests)
# ===========================================================================


def test_v048_t1_e6_subchain_embedded_in_parent_expands_and_routes_in_order(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="E6P1", prefix="A", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="E6-L1", model_id="gpt-5"), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="E6-L2", model_id="gpt-5-mini"), "leg")
    l3 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="E6-L3", model_id="gpt-5-nano"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-e6-l1")
    seed_key_http(app_client, leg_id=l2, secret="sk-e6-l2")
    seed_key_http(app_client, leg_id=l3, secret="sk-e6-l3")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-e6-sub", "name": "E6Sub"}),
            ("add_leg", {"template_id": "tpl-e6-sub", "leg_id": l1}),
            ("add_leg", {"template_id": "tpl-e6-sub", "leg_id": l2}),
            ("set_error_script", {"leg_id": l1, "preset": "custom", "rules": [{"on": "5xx", "action": "next_leg"}]}),
            ("set_error_script", {"leg_id": l2, "preset": "custom", "rules": [{"on": "5xx", "action": "next_leg"}]}),
            ("create_template", {"id": "tpl-e6-parent", "name": "E6Parent"}),
            ("set_attribute", {"template_id": "tpl-e6-parent", "attr": "items", "value": [{"type": "template", "template_id": "tpl-e6-sub"}, {"type": "leg", "leg_id": l3}]}),
        ],
    )
    cli = seed_client_http(app_client, name="E6OrderCli", text_tool_template="tpl-e6-parent")

    mock_upstream.script_responses("openai", [{"status_code": 500}, {"status_code": 502}, {"text": "l3-ok"}])
    resp = send_chat_proxy_http(app_client, cli["token"])
    assert resp.status_code == 200, resp.text
    assert [r.org_key for r in mock_upstream.requests] == ["sk-e6-l1", "sk-e6-l2", "sk-e6-l3"]


def test_v048_t1_e6_multi_level_nested_subchain_with_hooks_flattens_with_context(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(
        app_client,
        mock_upstream,
        prefix="E6Nest",
        p1_extra={"extra": {"ua_mode": "override", "user_agent": "OuterProv/1.0"}},
        p2_extra={"extra": {"ua_mode": "override", "user_agent": "LeafProv/1.0"}},
    )
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-e6-leaf", "name": "Leaf"}),
            ("add_leg", {"template_id": "tpl-e6-leaf", "leg_id": base["l2"]}),
            ("create_template", {"id": "tpl-e6-mid", "name": "Mid"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-e6-mid",
                    "attr": "items",
                    "value": [
                        {"type": "hook", "hook_type": "override_ua", "id": "hk-nest", "ua_mode": "override", "user_agent": "MidHook/2.0", "headers": {"X-Nest": "mid"}},
                        {"type": "template", "template_id": "tpl-e6-leaf"},
                    ],
                },
            ),
            ("create_template", {"id": "tpl-e6-top", "name": "Top"}),
            (
                "set_attribute",
                {
                    "template_id": "tpl-e6-top",
                    "attr": "items",
                    "value": [
                        {"type": "leg", "leg_id": base["l1"]},
                        {"type": "template", "template_id": "tpl-e6-mid"},
                    ],
                },
            ),
            ("set_error_script", {"leg_id": base["l1"], "preset": "custom", "rules": [{"on": "5xx", "action": "next_leg"}]}),
        ],
    )
    cli = seed_client_http(app_client, name="E6NestCli", text_tool_template="tpl-e6-top")

    mock_upstream.script_responses("openai", [{"status_code": 500}, {"text": "nested-leaf-ok"}])
    resp = send_chat_proxy_http(app_client, cli["token"])
    assert resp.status_code == 200, resp.text
    assert len(mock_upstream.requests) == 2
    assert mock_upstream.requests[0].headers_lower.get("user-agent") == "OuterProv/1.0"
    assert mock_upstream.requests[1].headers_lower.get("user-agent") == "MidHook/2.0"
    assert mock_upstream.requests[1].headers_lower.get("x-nest") == "mid"


def test_v048_t1_e6_subchain_crud_reorder_delete_and_state_persistence(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(app_client, mock_upstream, prefix="E6Crud")
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]

    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-e6-s1", "name": "S1"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-e6-s1", "leg_id": base["l1"]}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-e6-par", "name": "Par"}}).status_code == 200

    add_sub = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "add_leg", "args": {"template_id": "tpl-e6-par", "item": {"type": "template", "template_id": "tpl-e6-s1"}}},
    )
    assert add_sub.status_code == 200, add_sub.text

    reordered = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={
            "tool": "set_attribute",
            "args": {
                "template_id": "tpl-e6-par",
                "attr": "items",
                "value": [{"type": "leg", "leg_id": base["l2"]}, {"type": "template", "template_id": "tpl-e6-s1"}],
            },
        },
    )
    assert reordered.status_code == 200, reordered.text
    rev = reordered.json()["draft_revision"]

    diff = app_client.get(f"/api/routing/drafts/{did}/diff").json()
    assert diff["changes_count"] >= 1
    assert app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()["valid"] is True
    com = app_client.post(f"/api/routing/drafts/{did}/commit", json={"base_version": ver, "draft_revision": rev, "summary": "Persist subchain"})
    assert com.status_code == 200, com.text

    tpl = _get_template_from_state(app_client, "tpl-e6-par")
    items = tpl.get("items") or []
    assert [it["type"] for it in items] == ["leg", "template"]
    assert items[1]["template_id"] == "tpl-e6-s1"


def test_v048_t1_e6_cli_draft_subchain_add_move_remove_parity(app_client, isolated_env, run_nhctl, mock_upstream) -> None:
    base = _seed_2leg_base(app_client, mock_upstream, prefix="E6Cli")
    v0 = assert_cli_envelope(*run_nhctl(["state", "show", "--json"]))["data"]["version"]
    did = assert_cli_envelope(*run_nhctl(["draft", "create", "--base-version", str(v0), "--json"]))["data"]["draft_id"]

    assert_cli_envelope(*run_nhctl(["draft", "template", "create", did, "--id", "tpl-e6-sub-a", "--name", "SubA", "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "leg", "add", did, "--template", "tpl-e6-sub-a", "--leg", base["l1"], "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "template", "create", did, "--id", "tpl-e6-sub-b", "--name", "SubB", "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "leg", "add", did, "--template", "tpl-e6-sub-b", "--leg", base["l2"], "--json"]))

    assert_cli_envelope(*run_nhctl(["draft", "template", "create", did, "--id", "tpl-e6-cli-par", "--name", "CliPar", "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "leg", "add", did, "--template", "tpl-e6-cli-par", "--leg", base["l2"], "--json"]))
    assert_cli_envelope(
        *run_nhctl(["draft", "subchain", "add", did, "--template", "tpl-e6-cli-par", "--sub-template", "tpl-e6-sub-a", "--json"])
    )
    assert_cli_envelope(
        *run_nhctl(["draft", "subchain", "add", did, "--template", "tpl-e6-cli-par", "--sub-template", "tpl-e6-sub-b", "--json"])
    )
    assert_cli_envelope(
        *run_nhctl(["draft", "subchain", "move", did, "--template", "tpl-e6-cli-par", "--sub-template", "tpl-e6-sub-a", "--pos", "0", "--json"])
    )
    assert_cli_envelope(
        *run_nhctl(["draft", "subchain", "remove", did, "--template", "tpl-e6-cli-par", "--sub-template", "tpl-e6-sub-b", "--json"])
    )

    assert_cli_envelope(*run_nhctl(["draft", "validate", did, "--json"]))
    assert_cli_envelope(*run_nhctl(["draft", "commit", did, "--base-version", str(v0), "--summary", "CLI subchain ops", "--json"]))

    st = assert_cli_envelope(*run_nhctl(["state", "show", "--template", "tpl-e6-cli-par", "--json"]))["data"]
    tpl = next(t for t in st["templates"] if t["id"] == "tpl-e6-cli-par")
    items = tpl.get("items") or []
    assert [it["type"] for it in items] == ["template", "leg"]
    assert items[0]["template_id"] == "tpl-e6-sub-a"
    reload_app_snapshot(app_client, isolated_env)


def test_v048_t1_e6_subchain_simulator_traces_flattened_legs_and_failover(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(app_client, mock_upstream, prefix="E6Sim")
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]

    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-e6-sim-sub", "name": "SimSub"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-e6-sim-sub", "leg_id": base["l1"]}}).status_code == 200
    assert app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_error_script", "args": {"leg_id": base["l1"], "preset": "custom", "rules": [{"on": "5xx", "action": "next_leg"}]}},
    ).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-e6-sim-par", "name": "SimPar"}}).status_code == 200
    assert app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={
            "tool": "set_attribute",
            "args": {
                "template_id": "tpl-e6-sim-par",
                "attr": "items",
                "value": [{"type": "template", "template_id": "tpl-e6-sim-sub"}, {"type": "leg", "leg_id": base["l2"]}],
            },
        },
    ).status_code == 200

    sim = app_client.post(
        f"/api/routing/drafts/{did}/simulate",
        json={
            "template_id": "tpl-e6-sim-par",
            "request_type": "TEXT_TOOL",
            "simulated_failures": [{"leg_id": base["l1"], "error_class": "5xx"}],
        },
    )
    assert sim.status_code == 200, sim.text
    sj = sim.json()
    assert sj["final_status"] == 200
    assert sj["leg_id"] == base["l2"]
    assert " -> " in sj["path_summary"]
    assert base["l1"] in sj["path_summary"] and base["l2"] in sj["path_summary"]


def test_v048_t1_e6_subchain_client_slot_assignment_and_referenced_delete_guard(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(app_client, mock_upstream, prefix="E6Guard")
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-e6-child", "name": "E6Child"}),
            ("add_leg", {"template_id": "tpl-e6-child", "leg_id": base["l1"]}),
            ("create_template", {"id": "tpl-e6-root", "name": "E6Root"}),
            ("set_attribute", {"template_id": "tpl-e6-root", "attr": "items", "value": [{"type": "template", "template_id": "tpl-e6-child"}]}),
        ],
    )
    cli = seed_client_http(app_client, name="E6GuardCli", text_tool_template="tpl-e6-root")
    assert send_chat_proxy_http(app_client, cli["token"]).status_code == 200

    # Attempting to delete `tpl-e6-child` while `tpl-e6-root` embeds it must be blocked
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    del_resp = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "delete_template", "args": {"id": "tpl-e6-child"}})
    if del_resp.status_code == 200:
        val = app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()
        assert val["valid"] is False, f"Deleting referenced sub-template must fail validation: {val}"
    else:
        assert del_resp.status_code in (400, 409, 422)


# ===========================================================================
# E7 — `turn_limit_scope` (`"turn"` vs `"session"`) (6 tests)
# ===========================================================================


def test_v048_t1_e7_session_scope_counts_across_different_turn_ids_on_provider(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(
        app_client,
        mock_upstream,
        prefix="E7ProvSess",
        p1_extra={"max_requests_per_turn": 4, "turn_limit_scope": "session"},  # allow = 2
    )
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-e7-ps", "name": "E7ProvSess"}),
            ("add_leg", {"template_id": "tpl-e7-ps", "leg_id": base["l1"]}),
            ("add_leg", {"template_id": "tpl-e7-ps", "leg_id": base["l2"]}),
        ],
    )
    cli = seed_client_http(app_client, name="E7ProvSessCli", text_tool_template="tpl-e7-ps")

    # Different turn_ids within same session share the session ceiling (allow=2)
    assert send_chat_proxy_http(app_client, cli["token"], session_id="sess-a", turn_id="t-1").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-e7provsess-l1-1111"

    assert send_chat_proxy_http(app_client, cli["token"], session_id="sess-a", turn_id="t-2").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-e7provsess-l1-1111"

    # Turn 3 in same session -> skips L1 to L2
    assert send_chat_proxy_http(app_client, cli["token"], session_id="sess-a", turn_id="t-3").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-e7provsess-l2-2222"

    # Fresh session starts at 0 -> routes to L1 again
    assert send_chat_proxy_http(app_client, cli["token"], session_id="sess-b", turn_id="t-1").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-e7provsess-l1-1111"


def test_v048_t1_e7_turn_scope_resets_on_new_turn_id_same_session(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(
        app_client,
        mock_upstream,
        prefix="E7TurnRst",
        p1_extra={"max_requests_per_turn": 4, "turn_limit_scope": "turn"},  # allow = 2
    )
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-e7-tr", "name": "E7TurnRst"}),
            ("add_leg", {"template_id": "tpl-e7-tr", "leg_id": base["l1"]}),
            ("add_leg", {"template_id": "tpl-e7-tr", "leg_id": base["l2"]}),
        ],
    )
    cli = seed_client_http(app_client, name="E7TurnRstCli", text_tool_template="tpl-e7-tr")

    assert send_chat_proxy_http(app_client, cli["token"], session_id="sess-tr", turn_id="t-1").status_code == 200
    assert send_chat_proxy_http(app_client, cli["token"], session_id="sess-tr", turn_id="t-1").status_code == 200
    # 3rd call in t-1 exceeds allow=2 -> L2
    assert send_chat_proxy_http(app_client, cli["token"], session_id="sess-tr", turn_id="t-1").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-e7turnrst-l2-2222"

    # New turn_id t-2 in same session resets counter -> L1
    assert send_chat_proxy_http(app_client, cli["token"], session_id="sess-tr", turn_id="t-2").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-e7turnrst-l1-1111"


def test_v048_t1_e7_session_scope_on_leg_and_credential_levels(app_client, mock_upstream) -> None:
    p1 = extract_id(seed_provider_http(app_client, name="E7LC-P1", prefix="A", base_url=mock_upstream.base_url), "provider")
    p2 = extract_id(seed_provider_http(app_client, name="E7LC-P2", prefix="B", base_url=mock_upstream.base_url), "provider")
    l1 = extract_id(
        seed_leg_http(app_client, provider_id=p1, leg_id="E7LC-L1", model_id="gpt-5", max_requests_per_turn=4, turn_limit_scope="session"),
        "leg",
    )
    l2 = extract_id(seed_leg_http(app_client, provider_id=p2, leg_id="E7LC-L2", model_id="gpt-5-mini"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-e7lc-k1", label="K1", sort_order=1, max_requests_per_turn=3, turn_limit_scope="session")
    seed_key_http(app_client, leg_id=l1, secret="sk-e7lc-k2", label="K2", sort_order=2, max_requests_per_turn=3, turn_limit_scope="session")
    seed_key_http(app_client, leg_id=l2, secret="sk-e7lc-bak", label="Bak")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-e7-lc", "name": "E7LC"}),
            ("add_leg", {"template_id": "tpl-e7-lc", "leg_id": l1}),
            ("add_leg", {"template_id": "tpl-e7-lc", "leg_id": l2}),
        ],
    )
    cli = seed_client_http(app_client, name="E7LCCli", text_tool_template="tpl-e7-lc")

    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-lc", turn_id="t-1").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-e7lc-k1"

    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-lc", turn_id="t-2").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-e7lc-k2"

    assert send_chat_proxy_http(app_client, cli["token"], session_id="s-lc", turn_id="t-3").status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-e7lc-bak"


def test_v048_t1_e7_session_scope_hydration_across_app_restart_from_sqlite(isolated_env, mock_upstream) -> None:
    with open_live_daemon_process(isolated_env, log_name="e7_hyd_daemon1.log") as (base_url_1, _port_1):
        with httpx.Client(base_url=base_url_1, headers={"Origin": base_url_1}, trust_env=False, timeout=15.0) as c1:
            base = _seed_2leg_base(
                c1,
                mock_upstream,
                prefix="E7Hyd",
                l1_extra={"max_requests_per_turn": 4, "turn_limit_scope": "session"},  # allow = 2
            )
            commit_routing_ops_http(
                c1,
                ops=[
                    ("create_template", {"id": "tpl-e7-hyd", "name": "E7Hyd"}),
                    ("add_leg", {"template_id": "tpl-e7-hyd", "leg_id": base["l1"]}),
                    ("add_leg", {"template_id": "tpl-e7-hyd", "leg_id": base["l2"]}),
                ],
            )
            cli = seed_client_http(c1, name="E7HydCli", text_tool_template="tpl-e7-hyd")
            tok = cli["token"]

            assert send_chat_proxy_http(c1, tok, session_id="s-hyd", turn_id="t-1").status_code == 200
            assert mock_upstream.last_request("openai").org_key == "sk-e7hyd-l1-1111"
            assert send_chat_proxy_http(c1, tok, session_id="s-hyd", turn_id="t-2").status_code == 200
            assert mock_upstream.last_request("openai").org_key == "sk-e7hyd-l1-1111"

            # Wait for async SQLite log writer to flush both 2xx rows before terminating Daemon #1
            flush_deadline = time.monotonic() + 5.0
            while time.monotonic() < flush_deadline:
                lr = c1.get("/api/logs/requests?page=1&page_size=10")
                if lr.status_code == 200 and sum(1 for it in lr.json().get("items", []) if it.get("session_id") == "s-hyd") >= 2:
                    break
                time.sleep(0.05)

    # True cold process restart: fresh uvicorn subprocess with empty RAM cache hydrates from SQLite
    mock_upstream.clear()
    with open_live_daemon_process(isolated_env, log_name="e7_hyd_daemon2.log") as (base_url_2, _port_2):
        with httpx.Client(base_url=base_url_2, headers={"Origin": base_url_2}, trust_env=False, timeout=15.0) as c2:
            r3 = send_chat_proxy_http(c2, tok, session_id="s-hyd", turn_id="t-3")
            assert r3.status_code == 200, r3.text
            assert mock_upstream.last_request("openai").org_key == "sk-e7hyd-l2-2222"


def test_v048_t1_e7_rest_cli_turn_limit_scope_crud_and_simulator_parity(app_client, isolated_env, run_nhctl, mock_upstream) -> None:
    # 1. CLI provider/leg/key with --turn-limit-scope session
    assert_cli_envelope(
        *run_nhctl(
            [
                "provider", "add", "--id", "p-e7-cli", "--name", "E7CliP", "--prefix", "E",
                "--base-url", mock_upstream.base_url, "--protocol", "openai",
                "--max-requests-per-turn", "4", "--turn-limit-scope", "session", "--json",
            ]
        )
    )
    assert_cli_envelope(
        *run_nhctl(
            [
                "provider", "add", "--id", "p-e7-bak", "--name", "E7BakP", "--prefix", "B",
                "--base-url", mock_upstream.base_url, "--protocol", "openai", "--json",
            ]
        )
    )
    assert_cli_envelope(
        *run_nhctl(
            ["leg", "add", "--id", "E7-L1", "--provider", "p-e7-cli", "--name", "E7-L1", "--model", "gpt-5", "--max-requests-per-turn", "3", "--turn-limit-scope", "session", "--json"]
        )
    )
    assert_cli_envelope(*run_nhctl(["leg", "add", "--id", "E7-L2", "--provider", "p-e7-bak", "--name", "E7-L2", "--model", "gpt-5-mini", "--json"]))
    assert_cli_envelope(
        *run_nhctl(
            ["key", "add", "--leg", "E7-L2", "--type", "api_key", "--label", "K2", "--secret", "sk-e7cli-k2", "--json"]
        )
    )
    k_res = assert_cli_envelope(
        *run_nhctl(
            ["key", "add", "--leg", "E7-L1", "--type", "api_key", "--label", "K1", "--secret", "sk-e7cli-k1", "--max-requests-per-turn", "3", "--turn-limit-scope", "turn", "--json"]
        )
    )["data"]
    kid = extract_id(k_res, "credential", "key")
    assert_cli_envelope(*run_nhctl(["key", "update", kid, "--turn-limit-scope", "session", "--json"]))

    reload_app_snapshot(app_client, isolated_env)
    cat = app_client.get("/api/routing/catalog").json()
    prov = next(p for p in cat["providers"] if p["id"] == "p-e7-cli")
    leg = next(lg for lg in cat["legs"] if lg["id"] == "E7-L1")
    cred = next(c for c in leg["credentials"] if c["id"] == kid)
    assert prov["turn_limit_scope"] == "session"
    assert leg["turn_limit_scope"] == "session"
    assert cred["turn_limit_scope"] == "session"

    # REST PATCH toggle back to turn and simulate with session scope override
    assert app_client.patch("/api/legs/E7-L1", json={"turn_limit_scope": "turn"}).status_code == 200
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"id": "tpl-e7-sim", "name": "E7Sim"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-e7-sim", "leg_id": "E7-L1"}}).status_code == 200
    assert app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": "tpl-e7-sim", "leg_id": "E7-L2"}}).status_code == 200

    sim = app_client.post(
        f"/api/routing/drafts/{did}/simulate",
        json={"template_id": "tpl-e7-sim", "request_type": "TEXT_TOOL", "turn_request_count": 2, "turn_limit_scope": "session"},
    )
    assert sim.status_code == 200, sim.text
    assert sim.json()["final_status"] == 200
    assert sim.json()["leg_id"] == "E7-L2"


def test_v048_t1_e7_reactive_session_turn_limit_exceeded_marks_session_exhausted(app_client, mock_upstream) -> None:
    base = _seed_2leg_base(
        app_client,
        mock_upstream,
        prefix="E7ReSess",
        l1_extra={"max_requests_per_turn": 10, "turn_limit_scope": "session"},
    )
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-e7-rs", "name": "E7ReSess"}),
            ("add_leg", {"template_id": "tpl-e7-rs", "leg_id": base["l1"]}),
            ("add_leg", {"template_id": "tpl-e7-rs", "leg_id": base["l2"]}),
            ("set_error_script", {"leg_id": base["l1"], "preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}),
        ],
    )
    cli = seed_client_http(app_client, name="E7ReSessCli", text_tool_template="tpl-e7-rs")

    mock_upstream.enqueue("openai", {"status_code": 400, "json_body": {"error": {"message": "session_turn_limit_exceeded"}}})
    r1 = send_chat_proxy_http(app_client, cli["token"], session_id="s-re-1", turn_id="t-1")
    assert r1.status_code == 400, r1.text
    assert len(mock_upstream.requests) == 1

    # Different turn_id in SAME session stays exhausted -> 0 upstream calls -> 400
    r2 = send_chat_proxy_http(app_client, cli["token"], session_id="s-re-1", turn_id="t-2")
    assert r2.status_code == 400, r2.text
    assert len(mock_upstream.requests) == 1

    # Different session still routes to L1 -> 200
    mock_upstream.enqueue("openai", {"text": "fresh-session-ok"})
    r3 = send_chat_proxy_http(app_client, cli["token"], session_id="s-re-2", turn_id="t-1")
    assert r3.status_code == 200, r3.text
    assert len(mock_upstream.requests) == 2
