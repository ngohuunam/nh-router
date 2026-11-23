"""Tier 3 Opaque-Box E2E Tests: Cross-Feature Pairwise Combinations.

Covers multi-feature pairwise interactions across CLI (`nhctl`), Dual-Mode reload,
SSE events, HTTP control plane, 4x4 proxy translation, Capability AND-Gate,
Error Scripts, RC11/RC12, time_windows billing multipliers, optimistic locks,
and version undo (>=6 tests).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Sequence

import httpx

from tests.e2e.conftest import (
    commit_routing_ops_http,
    extract_id,
    seed_client_http,
    seed_key_http,
    seed_leg_http,
    seed_provider_http,
)


def _assert_cli_ok(
    code: int,
    payload: dict[str, Any] | None,
    stdout: str,
    stderr: str,
) -> dict[str, Any]:
    assert payload is not None, f"Expected JSON envelope, got code={code} stdout={stdout!r} stderr={stderr!r}"
    assert code == 0, f"Expected exit 0, got {code}: payload={payload} stderr={stderr!r}"
    assert payload.get("ok") is True, payload
    assert payload.get("error") is None, payload
    return payload


def _full_allow_caps(*, vision: str = "allow") -> dict[str, dict[str, Any]]:
    return {
        "TEXT": {"supported": True, "mode": "allow"},
        "TOOL": {"supported": True, "mode": "allow"},
        "VISION": {"supported": vision == "allow", "mode": vision},
        "IMAGE": {"supported": False, "mode": "block"},
        "VIDEO": {"supported": False, "mode": "block"},
    }


def _seed_2leg_chain_http(
    app_client: Any,
    mock_upstream: Any,
    *,
    leg1_id: str = "L-1",
    leg2_id: str = "L-2",
    leg1_proto: str = "openai",
    leg2_proto: str = "openai",
    leg1_model: str = "gpt-5",
    leg2_model: str = "gpt-5-mini",
    leg1_caps: dict[str, Any] | None = None,
    leg2_caps: dict[str, Any] | None = None,
    leg1_pricing: dict[str, Any] | None = None,
    leg2_pricing: dict[str, Any] | None = None,
    leg1_time_windows: list[dict[str, Any]] | None = None,
    leg2_time_windows: list[dict[str, Any]] | None = None,
    leg1_error_script: list[dict[str, Any]] | dict[str, Any] | None = None,
    template_name: str = "PairwiseChain",
    client_name: str = "PairwiseClient",
    assign_slots: Sequence[str] = ("TEXT_TOOL",),
) -> dict[str, Any]:
    p1 = extract_id(
        seed_provider_http(
            app_client,
            name=f"Prov1-{leg1_proto}",
            prefix="A",
            base_url=mock_upstream.base_url,
            protocol="gemini" if leg1_proto == "gemini_v1beta" else leg1_proto,
            protocol_capabilities={"origin_protocol": leg1_proto},
        ),
        "provider",
    )
    p2 = extract_id(
        seed_provider_http(
            app_client,
            name=f"Prov2-{leg2_proto}",
            prefix="B",
            base_url=mock_upstream.base_url,
            protocol="gemini" if leg2_proto == "gemini_v1beta" else leg2_proto,
            protocol_capabilities={"origin_protocol": leg2_proto},
        ),
        "provider",
    )

    l1_extra: dict[str, Any] = {}
    if leg1_time_windows is not None:
        l1_extra["time_windows_json"] = leg1_time_windows
    l2_extra: dict[str, Any] = {}
    if leg2_time_windows is not None:
        l2_extra["time_windows_json"] = leg2_time_windows

    l1 = extract_id(
        seed_leg_http(
            app_client,
            provider_id=p1,
            leg_id=leg1_id,
            model_id=leg1_model,
            name=leg1_id,
            capabilities=leg1_caps,
            protocol_capabilities={"origin_protocol": leg1_proto},
            pricing=leg1_pricing,
            **l1_extra,
        ),
        "leg",
    )
    l2 = extract_id(
        seed_leg_http(
            app_client,
            provider_id=p2,
            leg_id=leg2_id,
            model_id=leg2_model,
            name=leg2_id,
            capabilities=leg2_caps,
            protocol_capabilities={"origin_protocol": leg2_proto},
            pricing=leg2_pricing,
            **l2_extra,
        ),
        "leg",
    )
    k1 = extract_id(seed_key_http(app_client, leg_id=l1, secret="sk-chain-leg1-1111", label="L1Key"), "credential", "key")
    k2 = extract_id(seed_key_http(app_client, leg_id=l2, secret="sk-chain-leg2-2222", label="L2Key"), "credential", "key")

    st = app_client.get("/api/routing/state").json()
    base_ver = st["version"]
    draft = app_client.post("/api/routing/drafts", json={"base_version": base_ver}).json()
    did = draft["draft_id"]

    ct = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": template_name}}).json()
    tid = ct.get("template_id") or ct["template"]["id"]
    app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": l1}})
    op = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": l2}}).json()

    if leg1_error_script is not None:
        args = (
            {"leg_id": l1, "preset": "custom", "rules": leg1_error_script}
            if isinstance(leg1_error_script, list)
            else {"leg_id": l1, "preset": "custom", "rules": leg1_error_script}
        )
        op = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "set_error_script", "args": args}).json()

    val = app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()
    assert val["valid"] is True, val
    com = app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": base_ver, "draft_revision": op["draft_revision"], "summary": "Seed 2-leg chain"},
    )
    assert com.status_code == 200, com.text

    c_data = seed_client_http(app_client, name=client_name, text_tool_template=tid)
    extra_slots = [s for s in assign_slots if s != "TEXT_TOOL"]
    if extra_slots:
        commit_routing_ops_http(
            app_client,
            ops=[("assign_template", {"client_id": c_data["id"], "type": slot, "template": tid}) for slot in extra_slots],
            summary=f"Assign extra slots {extra_slots}",
        )
    return {
        "p1": p1,
        "p2": p2,
        "l1": l1,
        "l2": l2,
        "k1": k1,
        "k2": k2,
        "template_id": tid,
        "client_id": c_data["id"],
        "client_token": c_data["token"],
    }


# ===========================================================================
# Test 1: CLI -> Dual-Mode reload-snapshot -> SSE routing_committed -> Live Proxy
# ===========================================================================


def test_tier3_cli_dual_mode_reload_sse_routing_committed_and_live_proxy(
    live_daemon, run_nhctl, isolated_env, mock_upstream
) -> None:
    base_url, _port = live_daemon

    # 1. Seed provider, two legs (DM-1 and DM-2), keys, initial template (DM-1 only), and client via CLI
    _assert_cli_ok(
        *run_nhctl(
            [
                "provider",
                "add",
                "--id",
                "prov-dm",
                "--name",
                "DualModeProv",
                "--prefix",
                "D",
                "--base-url",
                mock_upstream.base_url,
                "--protocol",
                "openai",
                "--auth-mode",
                "api_key",
                "--billing-mode",
                "topup",
                "--json",
            ]
        )
    )
    _assert_cli_ok(*run_nhctl(["leg", "add", "--id", "DM-1", "--provider", "prov-dm", "--name", "DM-1", "--model", "gpt-5", "--json"]))
    _assert_cli_ok(*run_nhctl(["leg", "add", "--id", "DM-2", "--provider", "prov-dm", "--name", "DM-2", "--model", "gpt-5-mini", "--json"]))
    _assert_cli_ok(*run_nhctl(["key", "add", "--leg", "DM-1", "--type", "api_key", "--label", "K1", "--secret", "sk-dm-leg1-1111", "--json"]))
    _assert_cli_ok(*run_nhctl(["key", "add", "--leg", "DM-2", "--type", "api_key", "--label", "K2", "--secret", "sk-dm-leg2-2222", "--json"]))

    v0 = int(_assert_cli_ok(*run_nhctl(["state", "show", "--json"]))["data"]["version"])
    d0 = _assert_cli_ok(*run_nhctl(["draft", "create", "--base-version", str(v0), "--json"]))["data"]
    _assert_cli_ok(*run_nhctl(["draft", "template", "create", d0["draft_id"], "--id", "tpl-dm", "--name", "DM Route", "--json"]))
    _assert_cli_ok(*run_nhctl(["draft", "leg", "add", d0["draft_id"], "--template", "tpl-dm", "--leg", "DM-1", "--json"]))
    _assert_cli_ok(*run_nhctl(["draft", "validate", d0["draft_id"], "--json"]))
    c0 = _assert_cli_ok(*run_nhctl(["draft", "commit", d0["draft_id"], "--base-version", str(v0), "--summary", "Initial DM-1", "--json"]))["data"]
    v1 = int(c0["version"])

    client_env = _assert_cli_ok(*run_nhctl(["client", "add", "--name", "DMClient", "--template", "tpl-dm", "--json"]))["data"]
    client_token = client_env["token"] if "token" in client_env else client_env["client"]["token"]

    # Explicit Dual-Mode reload check (daemon_token) + confirm live proxy hits DM-1
    with httpx.Client(trust_env=False, timeout=15.0) as http:
        reload_resp = http.post(
            f"{base_url}/api/internal/reload-snapshot",
            headers={"X-Daemon-Token": isolated_env.daemon_token},
            json={},
        )
        assert reload_resp.status_code == 200, reload_resp.text

        mock_upstream.set_default("openai", text="from-dm-1")
        r1 = http.post(
            f"{base_url}/v1/chat/completions",
            headers={"Authorization": f"Bearer {client_token}"},
            json={"model": "gpt-5", "messages": [{"role": "user", "content": "ping 1"}], "stream": False},
        )
        assert r1.status_code == 200, r1.text
        up1 = mock_upstream.last_request("openai")
        assert up1 is not None and up1.org_key == "sk-dm-leg1-1111"

        # 2. Subscribe to SSE /api/events, wait for `connected`, then commit DM-2 switch via CLI
        ticket = http.post(f"{base_url}/api/sse/ticket", json={}, headers={"Origin": base_url}).json()["ticket"]
        seen_events: list[str] = []
        with http.stream("GET", f"{base_url}/api/events?ticket={ticket}") as sse:
            assert sse.status_code == 200
            lines = sse.iter_lines()
            for line in lines:
                if line.startswith("event:"):
                    ev = line.split(":", 1)[1].strip()
                    seen_events.append(ev)
                    if ev == "connected":
                        break

            d1 = _assert_cli_ok(*run_nhctl(["draft", "create", "--base-version", str(v1), "--json"]))["data"]
            _assert_cli_ok(*run_nhctl(["draft", "leg", "add", d1["draft_id"], "--template", "tpl-dm", "--leg", "DM-2", "--pos", "0", "--json"]))
            _assert_cli_ok(*run_nhctl(["draft", "leg", "remove", d1["draft_id"], "--template", "tpl-dm", "--leg", "DM-1", "--json"]))
            _assert_cli_ok(*run_nhctl(["draft", "validate", d1["draft_id"], "--json"]))
            c1 = _assert_cli_ok(
                *run_nhctl(["draft", "commit", d1["draft_id"], "--base-version", str(v1), "--summary", "Switch to DM-2", "--json"])
            )["data"]
            assert c1.get("daemon_synced") is True, c1

            for line in lines:
                if line.startswith("event:"):
                    ev = line.split(":", 1)[1].strip()
                    seen_events.append(ev)
                    if ev == "routing_committed":
                        break

        assert "connected" in seen_events
        assert "routing_committed" in seen_events, f"Expected routing_committed SSE event, got {seen_events}"

        # 3. Live proxy on running daemon immediately uses newly committed DM-2 without restart
        mock_upstream.set_default("openai", text="from-dm-2")
        r2 = http.post(
            f"{base_url}/v1/chat/completions",
            headers={"Authorization": f"Bearer {client_token}"},
            json={"model": "gpt-5", "messages": [{"role": "user", "content": "ping 2"}], "stream": False},
        )
        assert r2.status_code == 200, r2.text
        up2 = mock_upstream.last_request("openai")
        assert up2 is not None
        assert up2.org_key == "sk-dm-leg2-2222"
        assert up2.json_body["model"] == "gpt-5-mini"


# ===========================================================================
# Test 2: Full HTTP Lifecycle (Catalog -> Draft -> Commit -> Proxy -> Logs -> Dashboard -> Undo)
# ===========================================================================


def test_tier3_full_http_lifecycle_proxy_logs_dashboard_and_undo(app_client, mock_upstream) -> None:
    pricing = {"currency": "USD", "input_per_1m": 3.0, "cached_per_1m": 0.3, "output_per_1m": 15.0, "flat_per_request_vnd": 0.0}
    seeded = _seed_2leg_chain_http(
        app_client,
        mock_upstream,
        leg1_id="LC-1",
        leg2_id="LC-2",
        leg1_pricing=pricing,
        leg2_pricing=pricing,
        template_name="LifecycleT1",
        client_name="LifecycleClient",
    )

    # First proxy call routes via LC-1 (index 0 of LifecycleT1)
    mock_upstream.enqueue("openai", {"text": "hit-lc-1", "usage": {"prompt_tokens": 100, "cached_tokens": 40, "completion_tokens": 20}})
    r1 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}", "X-Session-Id": "sess-lc-1"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "msg 1"}], "stream": False},
    )
    assert r1.status_code == 200, r1.text
    assert mock_upstream.last_request("openai").org_key == "sk-chain-leg1-1111"

    # Draft 2: create LifecycleT2 with LC-2, simulate, validate, commit, assign to LifecycleClient
    v_before = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": v_before}).json()["draft_id"]
    t2 = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "LifecycleT2"}}).json()["template_id"]
    app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": t2, "leg_id": seeded["l2"]}})
    op_assign = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "assign_template", "args": {"client_id": seeded["client_id"], "type": "TEXT_TOOL", "template": t2}},
    ).json()

    sim = app_client.post(f"/api/routing/drafts/{did}/simulate", json={"client": "LifecycleClient", "request_type": "TEXT_TOOL"})
    assert sim.status_code == 200 and sim.json()["final_status"] == 200
    assert seeded["l2"] in sim.json()["path_summary"]

    val = app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()
    assert val["valid"] is True
    com = app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": v_before, "draft_revision": op_assign["draft_revision"], "summary": "Switch client to T2"},
    )
    assert com.status_code == 200, com.text

    # Second proxy call routes via LC-2
    mock_upstream.enqueue("openai", {"text": "hit-lc-2", "usage": {"prompt_tokens": 120, "cached_tokens": 60, "completion_tokens": 30}})
    r2 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}", "X-Session-Id": "sess-lc-1"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "msg 2"}], "stream": False},
    )
    assert r2.status_code == 200, r2.text
    assert mock_upstream.last_request("openai").org_key == "sk-chain-leg2-2222"

    # Logs: requests, detail attempts, turns, tags, JSONL export
    reqs = app_client.get("/api/logs/requests?page=1&page_size=25").json()
    assert reqs["total"] >= 2
    req_id = reqs["items"][0]["request_id"]
    detail = app_client.get(f"/api/logs/requests/{req_id}").json()
    assert len(detail["attempts"]) >= 1

    turns = app_client.get("/api/logs/turns?page=1&page_size=25").json()
    assert turns["total"] >= 1 and any(t["session_id"] == "sess-lc-1" for t in turns["items"])

    assert app_client.post(f"/api/logs/requests/{req_id}/tags", json={"tag": "tier3-lifecycle"}).status_code == 200
    assert any(t["tag"] == "tier3-lifecycle" for t in app_client.get("/api/logs/tags").json()["tags"])

    exp = app_client.get("/api/logs/export?format=jsonl&view=requests")
    assert exp.status_code == 200
    assert "sk-chain-leg1-1111" not in exp.text
    assert "sk-chain-leg2-2222" not in exp.text
    assert seeded["client_token"] not in exp.text
    jsonl_rows = [json.loads(line) for line in exp.text.splitlines() if line.strip()]
    assert len(jsonl_rows) >= 2

    # Dashboard KPIs
    dash = app_client.get("/api/dashboard/metrics?window_seconds=86400").json()
    assert dash["kpis"]["cache_hit"]["total_requests"] >= 2
    assert dash["kpis"]["cost_today"]["actual_cost_vnd"] > 0
    assert len(dash["recent_versions"]) >= 2

    # Undo back to v_before (LifecycleT1) -> third proxy call routes via LC-1 again
    undo = app_client.post("/api/routing/undo", json={})
    assert undo.status_code == 200, undo.text
    state_after = app_client.get("/api/routing/state").json()
    assert state_after["version"] == v_before + 2

    mock_upstream.enqueue("openai", {"text": "hit-lc-1-restored"})
    r3 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "msg 3"}], "stream": False},
    )
    assert r3.status_code == 200, r3.text
    assert mock_upstream.last_request("openai").org_key == "sk-chain-leg1-1111"


# ===========================================================================
# Test 3: Cross-Protocol Failover + Attempt Logs + RC12 Billing + Peak Window
# ===========================================================================


def test_tier3_cross_protocol_failover_attempts_rc12_and_peak_time_window(app_client, mock_upstream) -> None:
    cur_h = datetime.now(timezone.utc).hour
    start_h = (cur_h - 1) % 24
    end_h = (cur_h + 2) % 24
    peak_window = [
        {
            "id": "win-peak",
            "label": "Peak2x",
            "start_hour": start_h,
            "end_hour": end_h,
            "tz_offset": 0,
            "modifier": 2.0,
            "mode": "allow",
        }
    ]
    gem_pricing = {"currency": "USD", "input_per_1m": 1.0, "cached_per_1m": 0.1, "output_per_1m": 5.0, "flat_per_request_vnd": 0.0}

    seeded = _seed_2leg_chain_http(
        app_client,
        mock_upstream,
        leg1_id="OAI-Fail",
        leg2_id="GEM-Peak",
        leg1_proto="openai",
        leg2_proto="gemini_v1beta",
        leg1_model="gpt-5",
        leg2_model="gemini-2.5-pro",
        leg2_pricing=gem_pricing,
        leg2_time_windows=peak_window,
        leg1_error_script=[{"on": "5xx", "action": "retry", "times": 1, "then": "next_leg"}],
        template_name="CrossFailPeak",
        client_name="AnthropicCrossClient",
    )

    # Leg 1 (openai): 500 -> retry(1) -> 502 -> next_leg -> Leg 2 (gemini_v1beta): 200
    mock_upstream.script_responses("openai", [{"status_code": 500}, {"status_code": 502}])
    mock_upstream.enqueue(
        "gemini_v1beta",
        {
            "text": "Gemini peak fallback ok",
            "usage": {
                "promptTokenCount": 1000,
                "cachedContentTokenCount": 400,
                "candidatesTokenCount": 500,
                "thoughtsTokenCount": 100,
            },
        },
    )

    resp = app_client.post(
        "/v1/messages",
        headers={"x-api-key": seeded["client_token"], "anthropic-version": "2023-06-01"},
        json={
            "model": "claude-sonnet-4",
            "max_tokens": 512,
            "messages": [{"role": "user", "content": [{"type": "text", "text": "Failover across protocols"}]}],
            "stream": False,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["type"] == "message"
    assert any("Gemini peak fallback ok" in b.get("text", "") for b in body["content"] if b.get("type") == "text")

    oai_reqs = [r for r in mock_upstream.requests if r.route_key == "openai"]
    gem_reqs = [r for r in mock_upstream.requests if r.route_key == "gemini_v1beta"]
    assert len(oai_reqs) == 2, f"Expected 2 OpenAI attempts (initial + 1 retry), got {len(oai_reqs)}"
    assert len(gem_reqs) == 1

    # Verify attempt-level DB logs + RC12 inclusive totals + 2.0x peak multiplier
    log_item = app_client.get("/api/logs/requests?page=1&page_size=25").json()["items"][0]
    assert " -> " in log_item["path_summary"]
    assert log_item["input_tokens"] == 1000
    assert log_item["cached_tokens"] == 400
    assert log_item["output_tokens"] == 600
    assert log_item["total_tokens"] == 1600, "RC12: total_tokens must equal input_tokens + output_tokens without double-counting cached"

    # Base 1x USD = (600*1.0 + 400*0.1 + 600*5.0) / 1e6 = 0.00364 USD -> 1x VND = 92.456 -> 2x VND = 184.912
    expected_1x_vnd = 0.00364 * 25400.0
    assert log_item["cost_vnd"] > expected_1x_vnd * 1.8, (
        f"Expected 2.0x peak time_window multiplier (~{expected_1x_vnd * 2:.2f} VND), got {log_item['cost_vnd']}"
    )

    detail = app_client.get(f"/api/logs/requests/{log_item['request_id']}").json()
    attempts = detail["attempts"]
    assert len(attempts) == 3
    assert [a["status_code"] for a in attempts] == [500, 502, 200]
    assert attempts[-1]["cost_vnd"] > 0


# ===========================================================================
# Test 4: Capability AND-Gate Skip + gate_blocked_all & outcome=gate_blocked_only
# ===========================================================================


def test_tier3_capability_and_gate_skip_and_gate_blocked_only_filter(app_client, mock_upstream) -> None:
    seeded = _seed_2leg_chain_http(
        app_client,
        mock_upstream,
        leg1_id="G-TextOnly",
        leg2_id="G-VisionOK",
        leg1_caps=_full_allow_caps(vision="block"),
        leg2_caps=_full_allow_caps(vision="allow"),
        template_name="GateChain",
        client_name="GateClient",
        assign_slots=("TEXT_TOOL", "VISION"),
    )

    vision_payload = {
        "model": "gpt-5",
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Describe this image"},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgo="}},
                ],
            }
        ],
        "stream": False,
    }
    mock_upstream.enqueue("openai", {"text": "vision-ok-on-leg2"})

    # 1. VISION request must silently gate-skip G-TextOnly and succeed on G-VisionOK
    r_ok = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json=vision_payload,
    )
    assert r_ok.status_code == 200, r_ok.text
    assert len(mock_upstream.requests) == 1
    assert mock_upstream.requests[0].org_key == "sk-chain-leg2-2222"

    first_req_id = app_client.get("/api/logs/requests?page=1&page_size=25").json()["items"][0]["request_id"]
    first_detail = app_client.get(f"/api/logs/requests/{first_req_id}").json()
    assert any(a["leg_id"] == "G-TextOnly" and a["attempt_kind"] == "gate_blocked" for a in first_detail["attempts"])
    assert any(a["leg_id"] == "G-VisionOK" and a["status_code"] == 200 for a in first_detail["attempts"])

    # 2. Block VISION on G-VisionOK too -> all legs blocked -> 503 gate_blocked_all, zero upstream calls
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    op = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_attribute", "args": {"leg_id": "G-VisionOK", "attr": "VISION", "value": "block"}},
    ).json()
    app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": ver, "draft_revision": op["draft_revision"], "summary": "Block VISION on all legs"},
    )

    before_up_count = len(mock_upstream.requests)
    r_blk = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json=vision_payload,
    )
    assert r_blk.status_code == 503, r_blk.text
    assert len(mock_upstream.requests) == before_up_count

    # 3. Filter `/api/logs/requests?outcome=gate_blocked_only` finds the 503 request and excludes the 200 request
    filtered = app_client.get("/api/logs/requests?outcome=gate_blocked_only&page=1&page_size=25")
    assert filtered.status_code == 200, filtered.text
    f_items = filtered.json()["items"]
    assert len(f_items) == 1
    assert f_items[0]["status_code"] == 503
    assert f_items[0]["outcome_category"] == "gate_blocked_all"


# ===========================================================================
# Test 5: Concurrent Optimistic Lock Race (base_version & draft_revision)
# ===========================================================================


def test_tier3_concurrent_optimistic_lock_race_version_and_revision(app_client, mock_upstream) -> None:
    prov = extract_id(seed_provider_http(app_client, name="RaceProv", prefix="R", base_url=mock_upstream.base_url, protocol="openai"), "provider")
    leg = extract_id(seed_leg_http(app_client, provider_id=prov, leg_id="R-1", model_id="gpt-5"), "leg")

    v1 = app_client.get("/api/routing/state").json()["version"]
    draft_a = app_client.post("/api/routing/drafts", json={"base_version": v1}).json()
    draft_b = app_client.post("/api/routing/drafts", json={"base_version": v1}).json()
    did_a, did_b = draft_a["draft_id"], draft_b["draft_id"]

    # Stage ops on both drafts opened at v1
    ta = app_client.post(f"/api/routing/drafts/{did_a}/ops", json={"tool": "create_template", "args": {"name": "RaceA"}}).json()["template_id"]
    op_a = app_client.post(f"/api/routing/drafts/{did_a}/ops", json={"tool": "add_leg", "args": {"template_id": ta, "leg_id": leg}}).json()

    tb = app_client.post(f"/api/routing/drafts/{did_b}/ops", json={"tool": "create_template", "args": {"name": "RaceB"}}).json()["template_id"]
    op_b = app_client.post(f"/api/routing/drafts/{did_b}/ops", json={"tool": "add_leg", "args": {"template_id": tb, "leg_id": leg}}).json()

    # Draft A commits first -> v1 + 1
    com_a = app_client.post(
        f"/api/routing/drafts/{did_a}/commit",
        json={"base_version": v1, "draft_revision": op_a["draft_revision"], "summary": "Winner A"},
    )
    assert com_a.status_code == 200, com_a.text
    v2 = app_client.get("/api/routing/state").json()["version"]
    assert v2 == v1 + 1

    # Draft B attempts commit at stale base_version=v1 -> 409 Conflict
    com_b = app_client.post(
        f"/api/routing/drafts/{did_b}/commit",
        json={"base_version": v1, "draft_revision": op_b["draft_revision"], "summary": "Stale B"},
    )
    assert com_b.status_code == 409, f"Expected 409 conflict for stale draft B, got {com_b.status_code} {com_b.text}"
    assert app_client.get("/api/routing/state").json()["version"] == v2

    # Fresh draft on v2: verify stale draft_revision -> 409, then current draft_revision -> 200
    draft_c = app_client.post("/api/routing/drafts", json={"base_version": v2}).json()
    did_c = draft_c["draft_id"]
    stale_rev = draft_c["draft_revision"]
    tc = app_client.post(f"/api/routing/drafts/{did_c}/ops", json={"tool": "create_template", "args": {"name": "FreshC"}}).json()["template_id"]
    op_c = app_client.post(f"/api/routing/drafts/{did_c}/ops", json={"tool": "add_leg", "args": {"template_id": tc, "leg_id": leg}}).json()
    assert op_c["draft_revision"] > stale_rev

    bad_rev = app_client.post(
        f"/api/routing/drafts/{did_c}/commit",
        json={"base_version": v2, "draft_revision": stale_rev, "summary": "Stale revision"},
    )
    assert bad_rev.status_code == 409, bad_rev.text

    good_c = app_client.post(
        f"/api/routing/drafts/{did_c}/commit",
        json={"base_version": v2, "draft_revision": op_c["draft_revision"], "summary": "Fresh C"},
    )
    assert good_c.status_code == 200, good_c.text
    assert app_client.get("/api/routing/state").json()["version"] == v2 + 1


# ===========================================================================
# Test 6: CLI `draft apply -f plan.json` Dry Run vs `--commit` + Dual-Mode Sync
# ===========================================================================


def test_tier3_cli_draft_apply_dry_run_vs_commit_and_dual_mode_sync(
    live_daemon, run_nhctl, isolated_env, mock_upstream
) -> None:
    base_url, _port = live_daemon

    _assert_cli_ok(
        *run_nhctl(
            [
                "provider",
                "add",
                "--id",
                "prov-ap",
                "--name",
                "ApplyProv",
                "--prefix",
                "P",
                "--base-url",
                mock_upstream.base_url,
                "--protocol",
                "openai",
                "--auth-mode",
                "api_key",
                "--billing-mode",
                "topup",
                "--json",
            ]
        )
    )
    _assert_cli_ok(*run_nhctl(["leg", "add", "--id", "AP-1", "--provider", "prov-ap", "--name", "AP-1", "--model", "gpt-5", "--json"]))
    _assert_cli_ok(*run_nhctl(["leg", "add", "--id", "AP-2", "--provider", "prov-ap", "--name", "AP-2", "--model", "gpt-5-mini", "--max-context", "200000", "--json"]))
    _assert_cli_ok(*run_nhctl(["key", "add", "--leg", "AP-1", "--type", "api_key", "--label", "K1", "--secret", "sk-apply-1-1111", "--json"]))
    _assert_cli_ok(*run_nhctl(["key", "add", "--leg", "AP-2", "--type", "api_key", "--label", "K2", "--secret", "sk-apply-2-2222", "--json"]))

    v0 = int(_assert_cli_ok(*run_nhctl(["state", "show", "--json"]))["data"]["version"])
    d0 = _assert_cli_ok(*run_nhctl(["draft", "create", "--base-version", str(v0), "--json"]))["data"]
    _assert_cli_ok(*run_nhctl(["draft", "template", "create", d0["draft_id"], "--id", "tpl-apply", "--name", "ApplyTpl", "--json"]))
    _assert_cli_ok(*run_nhctl(["draft", "leg", "add", d0["draft_id"], "--template", "tpl-apply", "--leg", "AP-1", "--json"]))
    _assert_cli_ok(*run_nhctl(["draft", "commit", d0["draft_id"], "--base-version", str(v0), "--summary", "Init AP-1", "--json"]))
    c_data = _assert_cli_ok(*run_nhctl(["client", "add", "--name", "ApplyClient", "--template", "tpl-apply", "--json"]))["data"]
    client_token = c_data["token"] if "token" in c_data else c_data["client"]["token"]

    v_live = int(_assert_cli_ok(*run_nhctl(["state", "show", "--json"]))["data"]["version"])

    plan_path = isolated_env.tmp_path / "apply_plan.json"
    plan_path.write_text(
        json.dumps(
            {
                "summary": "Batch switch AP-1 -> AP-2",
                "ops": [
                    {"tool": "add_leg", "args": {"template_id": "tpl-apply", "leg_id": "AP-2", "pos": 0}},
                    {"tool": "remove_leg", "args": {"template_id": "tpl-apply", "leg_id": "AP-1"}},
                    {"tool": "set_attribute", "args": {"leg_id": "AP-2", "attr": "max_context", "value": 160000}},
                ],
            }
        ),
        encoding="utf-8",
    )

    # 1. Dry run (no --commit): validates/diffs cleanly, leaves live version and proxy route untouched
    dry = _assert_cli_ok(*run_nhctl(["draft", "apply", "-f", str(plan_path), "--json"]))["data"]
    assert dry.get("committed") is False or int(_assert_cli_ok(*run_nhctl(["state", "show", "--json"]))["data"]["version"]) == v_live

    state_after_dry = _assert_cli_ok(*run_nhctl(["state", "show", "--json"]))["data"]
    assert int(state_after_dry["version"]) == v_live
    tpl_dry = next(t for t in state_after_dry["templates"] if t["id"] == "tpl-apply")
    assert tpl_dry["leg_ids"] == ["AP-1"]

    with httpx.Client(trust_env=False, timeout=15.0) as http:
        r_dry = http.post(
            f"{base_url}/v1/chat/completions",
            headers={"Authorization": f"Bearer {client_token}"},
            json={"model": "gpt-5", "messages": [{"role": "user", "content": "dry"}], "stream": False},
        )
        assert r_dry.status_code == 200
        assert mock_upstream.last_request("openai").org_key == "sk-apply-1-1111"

        # 2. With --commit: updates live version, Dual-Mode syncs daemon & delivers SSE routing_committed
        ticket = http.post(f"{base_url}/api/sse/ticket", json={}, headers={"Origin": base_url}).json()["ticket"]
        seen_events: list[str] = []
        with http.stream("GET", f"{base_url}/api/events?ticket={ticket}") as sse:
            lines = sse.iter_lines()
            for line in lines:
                if line.startswith("event:"):
                    ev = line.split(":", 1)[1].strip()
                    seen_events.append(ev)
                    if ev == "connected":
                        break

            applied = _assert_cli_ok(*run_nhctl(["draft", "apply", "-f", str(plan_path), "--commit", "--json"]))["data"]
            assert int(applied["version"]) == v_live + 1
            assert applied.get("daemon_synced") is True, applied

            for line in lines:
                if line.startswith("event:"):
                    ev = line.split(":", 1)[1].strip()
                    seen_events.append(ev)
                    if ev == "routing_committed":
                        break

        assert "routing_committed" in seen_events
        state_after_commit = _assert_cli_ok(*run_nhctl(["state", "show", "--json"]))["data"]
        assert int(state_after_commit["version"]) == v_live + 1
        tpl_committed = next(t for t in state_after_commit["templates"] if t["id"] == "tpl-apply")
        assert tpl_committed["leg_ids"] == ["AP-2"]

        r_live = http.post(
            f"{base_url}/v1/chat/completions",
            headers={"Authorization": f"Bearer {client_token}"},
            json={"model": "gpt-5", "messages": [{"role": "user", "content": "committed"}], "stream": False},
        )
        assert r_live.status_code == 200
        assert mock_upstream.last_request("openai").org_key == "sk-apply-2-2222"


# ===========================================================================
# Test 7: RC11 Single-Retry 400 Recovery + Subscription Quota Failover & Logs
# ===========================================================================


def test_tier3_rc11_recovery_and_subscription_quota_preserves_key_in_logs(app_client, mock_upstream) -> None:
    p_sub = extract_id(
        seed_provider_http(
            app_client,
            name="SubAnthropic",
            prefix="S",
            base_url=mock_upstream.base_url,
            protocol="anthropic",
            billing_mode="subscription",
            protocol_capabilities={"origin_protocol": "anthropic"},
        ),
        "provider",
    )
    p_bak = extract_id(
        seed_provider_http(
            app_client,
            name="BakOpenAI",
            prefix="K",
            base_url=mock_upstream.base_url,
            protocol="openai",
            billing_mode="topup",
            protocol_capabilities={"origin_protocol": "openai"},
        ),
        "provider",
    )
    l_sub = extract_id(
        seed_leg_http(
            app_client,
            provider_id=p_sub,
            leg_id="SUB-1",
            model_id="claude-sonnet-4",
            protocol_capabilities={"origin_protocol": "anthropic", "thinking_api_style": "anthropic_adaptive"},
        ),
        "leg",
    )
    l_bak = extract_id(
        seed_leg_http(
            app_client,
            provider_id=p_bak,
            leg_id="BAK-1",
            model_id="gpt-5",
            protocol_capabilities={"origin_protocol": "openai"},
        ),
        "leg",
    )
    k_sub = extract_id(seed_key_http(app_client, leg_id=l_sub, secret="sk-sub-shared-1111"), "credential", "key")
    seed_key_http(app_client, leg_id=l_bak, secret="sk-bak-topup-2222")

    st = app_client.get("/api/routing/state").json()
    did = app_client.post("/api/routing/drafts", json={"base_version": st["version"]}).json()["draft_id"]
    tid = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "Rc11SubTpl"}}).json()["template_id"]
    app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": l_sub}})
    op = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": l_bak}}).json()
    app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": st["version"], "draft_revision": op["draft_revision"], "summary": "RC11 + sub failover"},
    )
    client = seed_client_http(app_client, name="Rc11SubClient", text_tool_template=tid)

    # First call: Anthropic RC11 thinking 400 -> automatic single-retry recovery -> 200
    mock_upstream.script_responses(
        "anthropic",
        [{"rc11_error": "anthropic_thinking"}, {"text": "rc11-recovered-ok"}],
    )
    r_rec = app_client.post(
        "/v1/messages",
        headers={"x-api-key": client["token"], "anthropic-version": "2023-06-01"},
        json={
            "model": "claude-sonnet-4",
            "max_tokens": 512,
            "thinking": {"type": "adaptive"},
            "messages": [
                {"role": "user", "content": [{"type": "text", "text": "Hi"}]},
                {
                    "role": "assistant",
                    "content": [
                        {"type": "thinking", "thinking": "prior", "signature": "bad_sig"},
                        {"type": "text", "text": "step 1"},
                    ],
                },
                {"role": "user", "content": [{"type": "text", "text": "Continue"}]},
            ],
            "stream": False,
        },
    )
    assert r_rec.status_code == 200, r_rec.text
    assert "rc11-recovered-ok" in r_rec.text

    # Second call: subscription 402 quota error -> jumps to BAK-1 WITHOUT marking k_sub dead
    mock_upstream.enqueue("anthropic", {"quota_error": "402"})
    mock_upstream.enqueue("openai", {"text": "bak-served-ok"})
    r_sub = app_client.post(
        "/v1/messages",
        headers={"x-api-key": client["token"], "anthropic-version": "2023-06-01"},
        json={
            "model": "claude-sonnet-4",
            "max_tokens": 512,
            "messages": [{"role": "user", "content": [{"type": "text", "text": "After quota"}]}],
            "stream": False,
        },
    )
    assert r_sub.status_code == 200, r_sub.text
    assert "bak-served-ok" in r_sub.text

    cat = app_client.get("/api/routing/catalog").json()
    sub_leg_cat = next(lg for lg in cat["legs"] if lg["id"] == l_sub)
    sub_cred = next(c for c in sub_leg_cat["credentials"] if c["id"] == k_sub)
    assert sub_cred["status"] != "dead", f"Subscription quota exhaustion must not kill shared credential: {sub_cred}"
