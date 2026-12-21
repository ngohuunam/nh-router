"""Tier 5 Adversarial Hardening E2E Tests (24 opaque-box scenarios).

Strictly opaque-box: ZERO imports from `app.atoms.*`. Exercises only public
`app.main.create_app`, `app.cli.__main__`, FastAPI HTTP/SSE/4x4 proxy endpoints,
and `tests/e2e/conftest.py` fixtures.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx
import pytest

from tests.e2e.conftest import (
    ROOT_DIR,
    commit_routing_ops_http,
    extract_id,
    seed_client_http,
    seed_key_http,
    seed_leg_http,
    seed_provider_http,
    seed_proxy_route_http,
)

UI_DIST_DIR = ROOT_DIR / "ui" / "dist"
ADMIN_HDR = {"Origin": "http://127.0.0.1:8000"}


# ===========================================================================
# Challenger 1 — 14 Opaque-Box Adversarial Tests
# ===========================================================================


def test_tier5_redact_upstream_token_scheme_quoted_and_query_secrets(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="openai",
        model_id="gpt-5",
        client_name="RedactT5Client",
        template_name="RedactT5Tpl",
    )
    leaked_tokens = (
        "tok_custom_998877",
        "hdr_quoted_554433",
        "AIzaFakeSecret1122",
        "q_secret_7766",
    )
    err_msg = (
        'Authorization: Token tok_custom_998877 | x-api-key: "hdr_quoted_554433" | '
        "https://up.example/v1beta/models/g:generateContent?key=AIzaFakeSecret1122&api_key=q_secret_7766"
    )
    mock_upstream.enqueue("openai", {"status_code": 401, "json_body": {"error": {"message": err_msg}}})

    resp = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": False},
    )
    assert resp.status_code in (400, 401, 502)
    for sec in leaked_tokens:
        assert sec not in resp.text

    logs_list = app_client.get("/api/logs/requests?page=1&page_size=10").json()
    assert logs_list["total"] >= 1
    req_id = logs_list["items"][0]["request_id"]
    detail = app_client.get(f"/api/logs/requests/{req_id}").json()
    exported = app_client.get("/api/logs/export?format=jsonl").text
    for blob in (json.dumps(logs_list), json.dumps(detail), exported):
        for sec in leaked_tokens:
            assert sec not in blob, f"Secret {sec!r} leaked in logs/export!"


def test_tier5_ssrf_ipv6_mapped_ula_nat64_obfuscated_ipv4_and_userinfo_blocked(
    app_client, run_nhctl, monkeypatch: pytest.MonkeyPatch
) -> None:
    all_targets = [
        "http://[::1]:8000/v1",
        "http://[::ffff:127.0.0.1]/v1",
        "http://[::ffff:169.254.169.254]/v1",
        "http://[::127.0.0.1]/v1",
        "http://[fc00::1]/v1",
        "http://[fe80::1]/v1",
        "http://[64:ff9b::127.0.0.1]/v1",
        "http://[2002:7f00:1::]/v1",
        "http://2130706433/v1",
        "http://0177.0.0.1/v1",
        "http://0x7f000001/v1",
        "http://100.64.0.1/v1",
        "http://user:pass@api.openai.com/v1",
        "https://api.openai.com/v1#frag",
        "https://api.openai.com:0/v1",
    ]
    non_loopback_blocked = [
        "http://[::ffff:169.254.169.254]/v1",
        "http://[fc00::1]/v1",
        "http://[fe80::1]/v1",
        "http://100.64.0.1/v1",
        "http://user:pass@api.openai.com/v1",
        "https://api.openai.com/v1#frag",
        "https://api.openai.com:0/v1",
    ]

    # Strict mode (NH_ALLOW_LOOPBACK_UPSTREAM=0): all 15 blocked via HTTP and CLI
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "0")
    for idx, url in enumerate(all_targets):
        r = app_client.post(
            "/api/providers",
            json={
                "name": f"SSRF-{idx}",
                "prefix": f"S{idx}",
                "base_url": url,
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        assert r.status_code in (400, 422), f"Expected SSRF block for {url}, got {r.status_code} {r.text}"

        code, env, _, _ = run_nhctl(
            [
                "provider",
                "add",
                "--name",
                f"CliSSRF-{idx}",
                "--prefix",
                f"C{idx}",
                "--base-url",
                url,
                "--protocol",
                "openai",
                "--json",
            ]
        )
        assert code == 6, f"Expected CLI exit 6 for {url}, got {code} {env}"

    # Loopback-allowed mode (NH_ALLOW_LOOPBACK_UPSTREAM=1): metadata/ULA/link-local/CGNAT/userinfo/frag/port0 still blocked
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    for idx, url in enumerate(non_loopback_blocked):
        r = app_client.post(
            "/api/providers",
            json={
                "name": f"SSRF-LB-{idx}",
                "prefix": f"L{idx}",
                "base_url": url,
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        assert r.status_code in (400, 422), f"Expected SSRF block in loopback mode for {url}, got {r.status_code}"


def test_tier5_csrf_sec_fetch_site_origin_null_and_admin_token_non_ascii(
    isolated_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi.testclient import TestClient
    from app.main import create_app

    app = create_app(db_path=isolated_env.db_path)
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/clients",
                headers={"Origin": "http://127.0.0.1:8000", "Sec-Fetch-Site": "cross-site"},
                json={"name": "Bad", "text_tool_template": "t1"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/clients",
                headers={"Origin": "null"},
                json={"name": "Bad", "text_tool_template": "t1"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/clients",
                headers={"Origin": "http://127.0.0.1:8000/badpath"},
                json={"name": "Bad", "text_tool_template": "t1"},
            ).status_code
            == 403
        )

    monkeypatch.setenv("NH_ADMIN_TOKEN", "adm-secret-1")
    with TestClient(app) as client:
        assert client.get("/api/clients", headers=ADMIN_HDR).status_code == 403
        assert client.get("/api/clients", headers={"X-Admin-Token": "adm-secret-1"}).status_code == 200

    # Raw non-ASCII Authorization bytes sent directly to ASGI must return 403 (never 500)
    async def _send_non_ascii_auth() -> int:
        status_out = 0
        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
            "path": "/api/clients", "raw_path": b"/api/clients", "query_string": b"",
            "headers": [(b"authorization", "Bearer mật_khẩu_🔥".encode("utf-8"))],
            "client": ("127.0.0.1", 50009), "server": ("127.0.0.1", 8000), "app": app,
        }
        async def receive() -> dict[str, Any]: return {"type": "http.request", "body": b"", "more_body": False}
        async def send(msg: dict[str, Any]) -> None:
            nonlocal status_out
            if msg["type"] == "http.response.start":
                status_out = int(msg["status"])
        await app(scope, receive, send)
        return status_out

    assert asyncio.run(_send_non_ascii_auth()) == 403


def test_tier5_agent_tool_reserved_actor_prefixes_and_proxy_headers_blocked(app_client) -> None:
    for bad_actor in ("ui:spoof", "assistant:cmdk", "cli:local", "system:admin"):
        r = app_client.post(
            "/api/agent/tool",
            headers={"X-Agent-Id": bad_actor},
            json={"tool": "get_route_state", "args": {}},
        )
        assert r.status_code == 403, f"Expected 403 for X-Agent-Id={bad_actor}, got {r.status_code}"

    for bad_hdrs in ({"Authorization": "Bearer fake"}, {"x-api-key": "fake"}):
        r = app_client.post("/api/agent/tool", headers=bad_hdrs, json={"tool": "get_route_state", "args": {}})
        assert r.status_code == 403


def test_tier5_sse_ticket_concurrent_single_use_race(live_daemon) -> None:
    base_url, _port = live_daemon
    t_resp = httpx.post(f"{base_url}/api/sse/ticket", headers={"Origin": base_url}, json={}, trust_env=False, timeout=10.0)
    assert t_resp.status_code == 200
    ticket = t_resp.json()["ticket"]

    barrier = threading.Barrier(2)

    def _consume_one() -> tuple[int, str]:
        barrier.wait(timeout=5.0)
        with httpx.Client(trust_env=False, timeout=10.0) as hc:
            with hc.stream("GET", f"{base_url}/api/events?ticket={ticket}") as resp:
                if resp.status_code != 200:
                    resp.read()
                    return resp.status_code, resp.text
                lines = []
                for ln in resp.iter_lines():
                    lines.append(ln)
                    if ln.startswith("event:") and "connected" in ln:
                        break
                return resp.status_code, "\n".join(lines)

    with ThreadPoolExecutor(max_workers=2) as ex:
        results = list(ex.map(lambda _: _consume_one(), range(2)))

    statuses = sorted(r[0] for r in results)
    assert statuses == [200, 401], f"Expected [200, 401], got {results}"
    ok_res = next(r for r in results if r[0] == 200)
    assert "connected" in ok_res[1]


def test_tier5_simulate_requested_model_promotion_and_max_output_zero(app_client, mock_upstream) -> None:
    prov = seed_provider_http(app_client, name="SimProto", prefix="SP", base_url=mock_upstream.base_url)
    pid = extract_id(prov, "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5", name="L-GPT5"), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="claude-sonnet-4", name="L-CS4"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-l1-1111")
    seed_key_http(app_client, leg_id=l2, secret="sk-l2-2222")

    st = app_client.get("/api/routing/state").json()
    did = app_client.post("/api/routing/drafts", json={"base_version": st["version"]}).json()["draft_id"]
    tid = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "MultiModel"}}).json()["template_id"]
    app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": l1}})
    op_rev = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": l2}}).json()["draft_revision"]

    sim = app_client.post(
        f"/api/routing/drafts/{did}/simulate",
        json={"template_id": tid, "requested_model": "claude-sonnet-4", "requested_max_output": 0},
    )
    assert sim.status_code == 200, sim.text
    assert sim.json()["final_status"] == 200
    assert sim.json()["leg_id"] == l2

    assert app_client.post(f"/api/routing/drafts/{did}/commit", json={"base_version": st["version"], "draft_revision": op_rev, "summary": "commit multi"}).status_code == 200
    cli = seed_client_http(app_client, name="MultiCli", text_tool_template=tid)
    pr = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {cli['token']}"},
        json={"model": "claude-sonnet-4", "messages": [{"role": "user", "content": "hi"}], "max_tokens": 0, "stream": False},
    )
    assert pr.status_code == 200, pr.text
    assert mock_upstream.last_request("openai").json_body["model"] == "claude-sonnet-4"


def test_tier5_catalog_blank_update_and_null_bounds_rejected_400(app_client, run_nhctl, mock_upstream) -> None:
    prov = seed_provider_http(app_client, name="KeepProv", prefix="KP", base_url=mock_upstream.base_url)
    pid = extract_id(prov, "provider")
    leg = seed_leg_http(app_client, provider_id=pid, model_id="gpt-5", name="KeepLeg")
    lid = extract_id(leg, "leg")

    assert app_client.patch(f"/api/providers/{pid}", json={"name": "   ", "prefix": ""}).status_code == 400
    assert app_client.patch(f"/api/legs/{lid}", json={"name": "", "model_id": "  "}).status_code == 400
    r_bad_leg = app_client.post("/api/legs", json={"provider_id": pid, "name": "Bad", "model_id": "m", "max_context": None})
    assert r_bad_leg.status_code in (400, 422)

    assert run_nhctl(["provider", "update", pid, "--name", "   ", "--json"])[0] == 2
    assert run_nhctl(["leg", "update", lid, "--model", "   ", "--json"])[0] == 2

    cat = app_client.get("/api/routing/catalog").json()
    p_cur = next(p for p in cat["providers"] if p["id"] == pid)
    l_cur = next(lg for lg in cat["legs"] if lg["id"] == lid)
    assert p_cur["name"] == "KeepProv" and p_cur["prefix"] == "KP"
    assert l_cur["name"] == "KeepLeg" and l_cur["model_id"] == "gpt-5"


def test_tier5_gate_nan_time_window_and_falsy_supported_zero_blocked(app_client, isolated_env, mock_upstream) -> None:
    prov = seed_provider_http(app_client, name="GateProv", prefix="GP", base_url=mock_upstream.base_url)
    pid = extract_id(prov, "provider")
    zero_caps = {"TEXT": {"supported": 0, "mode": "allow"}, "TOOL": {"supported": True, "mode": "allow"}}
    r_bad_caps = app_client.post(
        "/api/legs",
        json={"provider_id": pid, "name": "gpt-5", "model_id": "gpt-5", "capabilities_json": zero_caps},
    )
    assert r_bad_caps.status_code == 400
    assert "boolean" in r_bad_caps.json()["detail"]

    leg = seed_leg_http(app_client, provider_id=pid, model_id="gpt-5")
    lid = extract_id(leg, "leg")
    seed_key_http(app_client, leg_id=lid, secret="sk-gate-1111")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-gate0", "name": "GateZero"}),
            ("add_leg", {"template_id": "tpl-gate0", "leg_id": lid}),
        ],
    )
    cli = seed_client_http(app_client, name="GateZeroCli", text_tool_template="tpl-gate0")

    with sqlite3.connect(isolated_env.db_path) as conn:
        conn.execute("UPDATE legs SET capabilities_json = ? WHERE id = ?", (json.dumps(zero_caps), lid))
        conn.commit()
    rel = app_client.post("/api/internal/reload-snapshot", headers={"X-Daemon-Token": isolated_env.daemon_token}, json={})
    assert rel.status_code == 200, rel.text

    mock_upstream.clear()
    pr = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {cli['token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": False},
    )
    assert pr.status_code == 503
    assert pr.json()["error"]["code"] == "gate_blocked_all"
    assert mock_upstream.requests == []

    # Invalid time_window modifiers ("NaN", -1.0) rejected eagerly by set_attribute AND by draft validate if seeded directly
    st = app_client.get("/api/routing/state").json()
    did = app_client.post("/api/routing/drafts", json={"base_version": st["version"]}).json()["draft_id"]
    bad_tw = [{"start_hour": 1, "end_hour": 2, "modifier": "NaN"}]
    r_bad_op = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_attribute", "args": {"leg_id": lid, "attr": "time_windows", "value": bad_tw}},
    )
    assert r_bad_op.status_code == 400
    with sqlite3.connect(isolated_env.db_path) as conn:
        row = conn.execute("SELECT state_json FROM routing_drafts WHERE draft_id = ?", (did,)).fetchone()
        st_d = json.loads(row[0])
        st_d.setdefault("leg_overrides", {}).setdefault(lid, {})["time_windows"] = bad_tw
        conn.execute("UPDATE routing_drafts SET state_json = ? WHERE draft_id = ?", (json.dumps(st_d), did))
        conn.commit()
    val = app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()
    assert val["valid"] is False and val["errors"]


def test_tier5_error_script_beyond_24_dispatches_and_oauth_reauth_required(app_client, mock_upstream) -> None:
    prov = seed_provider_http(app_client, name="ErrCapProv", prefix="EC", base_url=mock_upstream.base_url)
    pid = extract_id(prov, "provider")
    leg_ids: list[str] = []
    for i in range(5):
        lid = extract_id(
            seed_leg_http(
                app_client,
                provider_id=pid,
                model_id="gpt-5",
                name=f"CapLeg-{i}",
                error_script_preset="persistent",
            ),
            "leg",
        )
        seed_key_http(app_client, leg_id=lid, secret=f"sk-cap-{i}-9999", cred_type="oauth" if i == 0 else "api_key")
        leg_ids.append(lid)

    st = app_client.get("/api/routing/state").json()
    did = app_client.post("/api/routing/drafts", json={"base_version": st["version"]}).json()["draft_id"]
    tid = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "CapChain"}}).json()["template_id"]
    for lid in leg_ids:
        app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": lid}})
        app_client.post(
            f"/api/routing/drafts/{did}/ops",
            json={
                "tool": "set_error_script",
                "args": {"leg_id": lid, "preset": "custom", "rules": [{"on": "5xx", "action": "retry", "times": 10, "then": "next_leg"}]},
            },
        )

    # (a) Each leg follows its 10 retries and next_leg action; no implicit attempt cap truncates the chain.
    sim = app_client.post(
        f"/api/routing/drafts/{did}/simulate",
        json={
            "template_id": tid,
            "simulated_failures": [{"leg_id": lid, "error_class": "5xx", "repeat": 11} for lid in leg_ids],
        },
    )
    assert sim.status_code == 200
    assert sim.json()["final_status"] == 502
    assert len(sim.json()["steps"]) == 55

    # (b) Commit 2-leg subset (OAuth L0 -> API key L1), return 401 on L0 -> reauth_required + failover to L1
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-oauth-fo", "name": "OAuthFailover"}),
            ("add_leg", {"template_id": "tpl-oauth-fo", "leg_id": leg_ids[0]}),
            ("add_leg", {"template_id": "tpl-oauth-fo", "leg_id": leg_ids[1]}),
        ],
    )
    cli = seed_client_http(app_client, name="OAuthCli", text_tool_template="tpl-oauth-fo")
    mock_upstream.enqueue("openai", {"status_code": 401, "json_body": {"error": {"message": "oauth expired"}}})
    mock_upstream.enqueue("openai", {"json_body": {"id": "c-ok", "model": "gpt-5", "choices": [{"index": 0, "message": {"role": "assistant", "content": "recovered-after-oauth"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}}})

    pr = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {cli['token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": False},
    )
    assert pr.status_code == 200, pr.text
    assert pr.json()["choices"][0]["message"]["content"] == "recovered-after-oauth"

    cat = app_client.get("/api/routing/catalog").json()
    l0 = next(x for x in cat["legs"] if x["id"] == leg_ids[0])
    assert l0["credentials"][0]["status"] == "reauth_required"


def test_tier5_billing_cny_zero_dollar_free_leg_and_clamped_cached_tokens(app_client, mock_upstream) -> None:
    prov = seed_provider_http(app_client, name="BillProv", prefix="BP", base_url=mock_upstream.base_url)
    pid = extract_id(prov, "provider")
    l_free = extract_id(
        seed_leg_http(
            app_client,
            provider_id=pid,
            model_id="free-model",
            pricing={"currency": "USD", "input_per_1m": 0.0, "output_per_1m": 0.0},
        ),
        "leg",
    )
    l_cny = extract_id(
        seed_leg_http(
            app_client,
            provider_id=pid,
            model_id="cny-model",
            pricing={"currency": "CNY", "input_per_1m": 10.0, "cached_per_1m": 1.0, "output_per_1m": 20.0},
        ),
        "leg",
    )
    seed_key_http(app_client, leg_id=l_free, secret="sk-free-1111")
    seed_key_http(app_client, leg_id=l_cny, secret="sk-cny-2222")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-bill", "name": "BillChain"}),
            ("add_leg", {"template_id": "tpl-bill", "leg_id": l_free}),
            ("add_leg", {"template_id": "tpl-bill", "leg_id": l_cny}),
        ],
    )
    cli = seed_client_http(app_client, name="BillCli", text_tool_template="tpl-bill")

    mock_upstream.enqueue("openai", {"json_body": {"id": "b1", "model": "free-model", "choices": [{"index": 0, "message": {"role": "assistant", "content": "free"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}}})
    r1 = app_client.post("/v1/chat/completions", headers={"Authorization": f"Bearer {cli['token']}"}, json={"model": "free-model", "messages": [{"role": "user", "content": "hi"}], "stream": False})
    assert r1.status_code == 200

    mock_upstream.enqueue("openai", {"json_body": {"id": "b2", "model": "cny-model", "choices": [{"index": 0, "message": {"role": "assistant", "content": "cny"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "prompt_tokens_details": {"cached_tokens": 999}}}})
    r2 = app_client.post("/v1/chat/completions", headers={"Authorization": f"Bearer {cli['token']}"}, json={"model": "cny-model", "messages": [{"role": "user", "content": "hi"}], "stream": False})
    assert r2.status_code == 200

    items = app_client.get("/api/logs/requests?page=1&page_size=10").json()["items"]
    by_model = {it["model_id"]: it for it in items}
    assert by_model["free-model"]["cost_vnd"] == 0.0
    assert by_model["cny-model"]["cost_vnd"] >= 0.0


def test_tier5_undo_version_after_purged_intermediate_version(app_client, isolated_env, mock_upstream) -> None:
    prov = seed_provider_http(app_client, name="UndoPurge", prefix="UP", base_url=mock_upstream.base_url)
    pid = extract_id(prov, "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-v2", "name": "V2"}),
            ("add_leg", {"template_id": "tpl-v2", "leg_id": lid}),
            ("set_attribute", {"leg_id": lid, "attr": "max_context", "value": 100000}),
        ],
        summary="v2",
    )
    commit_routing_ops_http(
        app_client,
        ops=[("set_attribute", {"leg_id": lid, "attr": "max_context", "value": 50000})],
        summary="v3",
    )

    with sqlite3.connect(isolated_env.db_path) as conn:
        conn.execute("DELETE FROM routing_versions WHERE version = 2")
        conn.commit()

    undo_resp = app_client.post("/api/routing/undo", json={"target_version": 1})
    assert undo_resp.status_code == 200, undo_resp.text
    assert undo_resp.json()["version"] == 4
    st = app_client.get("/api/routing/state").json()
    assert st["version"] == 4 and st["templates"] == []


def test_tier5_cli_internal_assistant_ask_own_draft_and_draft_apply_dir_exit2(
    run_nhctl, isolated_env, mock_upstream
) -> None:
    # Seed a base provider/leg/template so ask can propose cloning or creating
    run_nhctl(["provider", "add", "--id", "p-ask", "--name", "AskProv", "--prefix", "AK", "--base-url", mock_upstream.base_url, "--protocol", "openai", "--json"])
    run_nhctl(["leg", "add", "--id", "AK-1", "--provider", "p-ask", "--model", "gpt-5", "--json"])

    env_asst = {"NH_CLI_DEFAULT_PRINCIPAL": "internal_assistant"}
    c_ask, e_ask, _, _ = run_nhctl(["ask", "tạo template mới tên AsstSelf", "--json"], env_overrides=env_asst)
    assert c_ask == 0 and e_ask is not None
    did = e_ask["data"]["draft_id"]

    assert run_nhctl(["draft", "validate", did, "--json"], env_overrides=env_asst)[0] == 0
    assert run_nhctl(["draft", "commit", did, "--base-version", "1", "--revision", "1", "--json"], env_overrides=env_asst)[0] == 5
    assert run_nhctl(["draft", "discard", did, "--json"], env_overrides=env_asst)[0] == 0

    tmp_dir = isolated_env.tmp_path / "dir_not_file"
    tmp_dir.mkdir()
    assert run_nhctl(["draft", "apply", "-f", str(tmp_dir), "--json"])[0] == 2

    c_env, e_env, out_env, _ = run_nhctl(["state", "show"], env_overrides={"NH_OUTPUT": "json"})
    assert c_env == 0
    parsed = json.loads(out_env)
    assert parsed["ok"] is True and "version" in parsed["data"]


def test_tier5_cli_provider_probe_ignores_http_proxy_env(run_nhctl, mock_upstream) -> None:
    run_nhctl(["provider", "add", "--id", "p-noproxy", "--name", "NoProxy", "--prefix", "NP", "--base-url", mock_upstream.base_url, "--protocol", "openai", "--json"])
    c, env, _, _ = run_nhctl(
        ["provider", "probe", "p-noproxy", "--json"],
        env_overrides={"HTTP_PROXY": "http://127.0.0.1:1", "HTTPS_PROXY": "http://127.0.0.1:1"},
    )
    assert c == 0 and env is not None and env["data"]["ok"] is True


def test_tier5_concurrent_sqlite_wal_writes_and_proxy_reads(live_daemon, run_nhctl, mock_upstream) -> None:
    base_url, _port = live_daemon
    with httpx.Client(base_url=base_url, headers={"Origin": base_url}, trust_env=False, timeout=10.0) as hc:
        seeded = seed_proxy_route_http(hc, mock_upstream, client_name="WalCli", template_name="WalTpl")
        r0 = hc.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {seeded['client_token']}"},
            json={"model": "gpt-5", "messages": [{"role": "user", "content": "seed-log"}], "stream": False},
        )
        assert r0.status_code == 200
        req_id = hc.get("/api/logs/requests?page=1&page_size=5").json()["items"][0]["request_id"]

    errors: list[str] = []

    def _proxy_worker(i: int) -> None:
        with httpx.Client(base_url=base_url, trust_env=False, timeout=10.0) as hc:
            r = hc.post(
                "/v1/chat/completions",
                headers={"Authorization": f"Bearer {seeded['client_token']}"},
                json={"model": "gpt-5", "messages": [{"role": "user", "content": f"w-{i}"}], "stream": False},
            )
            if r.status_code in (500, 503):
                errors.append(f"proxy {i}: {r.status_code} {r.text}")

    def _tag_worker(i: int) -> None:
        with httpx.Client(base_url=base_url, headers={"Origin": base_url}, trust_env=False, timeout=10.0) as hc:
            r = hc.post(f"/api/logs/requests/{req_id}/tags", json={"tag": f"wal-t-{i}"})
            if r.status_code in (500, 503):
                errors.append(f"tag {i}: {r.status_code} {r.text}")

    def _cli_worker(i: int) -> None:
        c, _, _, err = run_nhctl(["provider", "update", seeded["provider_id"], "--plan-name", f"Plan-{i}", "--json"])
        if c != 0:
            errors.append(f"cli {i}: exit={c} {err}")

    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(_proxy_worker, i) for i in range(4)] + [ex.submit(_tag_worker, i) for i in range(3)] + [ex.submit(_cli_worker, i) for i in range(2)]
        for f in futs:
            f.result()
    assert errors == [], f"WAL concurrency errors: {errors}"


# ===========================================================================
# Challenger 2 — 10 Opaque-Box Adversarial Tests
# ===========================================================================


def test_t5_media_provider_extra_auth_headers_stripped(app_client, mock_upstream) -> None:
    prov = seed_provider_http(
        app_client,
        name="MediaAuthHygiene",
        prefix="MA",
        base_url=mock_upstream.base_url,
        protocol="openai",
        extra={
            "extra_headers": {"x-api-key": "rogue-ant", "x-goog-api-key": "rogue-goog", "authorization": "Bearer rogue-oa"},
            "headers": {"X-Custom-Media": "ok"},
        },
    )
    pid = extract_id(prov, "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-image-1", capabilities={"TEXT": {"supported": True, "mode": "allow"}, "IMAGE": {"supported": True, "mode": "allow"}, "VIDEO": {"supported": True, "mode": "allow"}}), "leg")
    seed_key_http(app_client, leg_id=lid, secret="sk-real-media-9999")
    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-media-hyg", "name": "MediaHyg"}),
            ("add_leg", {"template_id": "tpl-media-hyg", "leg_id": lid}),
        ],
    )
    cli = seed_client_http(app_client, name="MediaHygCli", text_tool_template="tpl-media-hyg")
    commit_routing_ops_http(
        app_client,
        ops=[
            ("assign_template", {"client_id": cli["id"], "type": "IMAGE", "template": "tpl-media-hyg"}),
            ("assign_template", {"client_id": cli["id"], "type": "VIDEO", "template": "tpl-media-hyg"}),
        ],
    )

    for ep, body in (
        ("/v1/images/generations", {"model": "gpt-image-1", "prompt": "cat"}),
        ("/v1/videos/generations", {"model": "gpt-image-1", "prompt": "wave"}),
    ):
        mock_upstream.clear()
        r = app_client.post(ep, headers={"Authorization": f"Bearer {cli['token']}"}, json=body)
        assert r.status_code == 200, r.text
        req = mock_upstream.requests[-1]
        assert req.headers_lower["authorization"] == "Bearer sk-real-media-9999"
        assert req.headers_lower.get("x-custom-media") == "ok"
        assert "x-api-key" not in req.headers_lower
        assert "x-goog-api-key" not in req.headers_lower


def test_t5_duplicate_anthropic_version_httpx_headers_coalescing(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="anthropic",
        model_id="claude-sonnet-4",
        client_name="AntVerCli",
        template_name="AntVerTpl",
    )

    async def _send() -> httpx.Response:
        transport = httpx.ASGITransport(app=app_client.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver", trust_env=False) as ac:
            return await ac.post(
                "/v1/messages",
                headers=[
                    ("x-api-key", seeded["client_token"]),
                    ("Anthropic-Version", "2023-06-01"),
                    ("anthropic-version", "2024-01-01"),
                ],
                json={"model": "claude-sonnet-4", "max_tokens": 32, "messages": [{"role": "user", "content": "hi"}]},
            )

    resp = asyncio.run(_send())
    assert resp.status_code == 200, resp.text
    up_req = mock_upstream.last_request("anthropic")
    assert up_req is not None
    av_vals = [v for k, v in up_req.raw_headers if k.lower() == "anthropic-version"]
    assert len(av_vals) == 1 and "," not in av_vals[0]


def test_t5_malformed_non_utf8_nan_infinity_and_chunked_oversize_proxy_bodies(
    app_client, mock_upstream, monkeypatch: pytest.MonkeyPatch
) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="openai",
        model_id="gpt-5",
        client_name="BadBodyCli",
        template_name="BadBodyTpl",
        assign_slots=("TEXT_TOOL", "IMAGE"),
    )
    monkeypatch.setenv("NH_ROUTER_MAX_BODY_BYTES", "100")
    tok = seeded["client_token"]
    mock_upstream.clear()

    async def _run_cases() -> None:
        transport = httpx.ASGITransport(app=app_client.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver", trust_env=False) as ac:
            for ep in ("/v1/chat/completions", "/v1/messages", "/v1/responses", "/v1/images/generations"):
                for bad in (
                    b"\xff\xfe\x00\x01",
                    b'{"model":"gpt-5","temperature":NaN,"messages":[{"role":"user","content":"hi"}]}',
                    b'{"model":"gpt-5","max_tokens":Infinity,"messages":[{"role":"user","content":"hi"}]}',
                ):
                    r = await ac.post(ep, headers={"Authorization": f"Bearer {tok}", "content-type": "application/json"}, content=bad)
                    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_json", f"{ep}: {r.status_code} {r.text}"

                async def _chunked():
                    yield b'{"model":"gpt-5",'
                    yield b'"messages":[{"role":"user","content":"' + (b"x" * 120) + b'"}]}'

                r_over = await ac.post(ep, headers={"Authorization": f"Bearer {tok}", "content-type": "application/json"}, content=_chunked())
                assert r_over.status_code == 413 and r_over.json()["error"]["code"] == "payload_too_large"

    asyncio.run(_run_cases())
    assert mock_upstream.requests == []


def test_t5_query_param_key_auth_never_leaks_on_400_502_or_exports(
    app_client, mock_upstream
) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="openai",
        model_id="gpt-5",
        client_name="QuerySecretCli",
        template_name="QuerySecretTpl",
    )
    tok = "opaque-query-secret-98765"
    rot = app_client.post(f"/api/clients/{seeded['client_id']}/rotate-token", json={"new_token": tok})
    assert rot.status_code == 200 and rot.json().get("token") == tok

    mock_upstream.enqueue("openai", {"status_code": 502, "json_body": {"error": {"message": f"upstream fail 1 for ?key={tok}"}}})
    mock_upstream.enqueue("openai", {"status_code": 502, "json_body": {"error": {"message": f"upstream fail 2 for ?key={tok}"}}})
    r502 = app_client.post(
        f"/v1beta/models/gemini-2.5-pro:generateContent?key={tok}",
        json={"contents": [{"role": "user", "parts": [{"text": "hi"}]}]},
    )
    assert r502.status_code == 502
    assert tok not in r502.text

    r400 = app_client.post(
        f"/v1/responses?key={tok}",
        json={"model": "gpt-5", "previous_response_id": "resp_1", "input": "hi"},
    )
    assert r400.status_code == 400
    assert tok not in r400.text

    reqs = app_client.get("/api/logs/requests?page=1&page_size=10").json()
    assert tok not in json.dumps(reqs)
    for it in reqs["items"]:
        det = app_client.get(f"/api/logs/requests/{it['request_id']}").json()
        assert tok not in json.dumps(det)
    for fmt in ("json", "jsonl", "csv"):
        exp = app_client.get(f"/api/logs/export?format={fmt}").text
        assert tok not in exp


def test_t5_static_ui_never_masks_unknown_api_or_v1_methods(isolated_env) -> None:
    from fastapi.testclient import TestClient
    from app.main import create_app

    assert UI_DIST_DIR.is_dir()
    app = create_app(db_path=isolated_env.db_path, ui_dist_dir=UI_DIST_DIR)
    with TestClient(app) as client:
        for method, path in (
            ("GET", "/api/nonexistent"),
            ("POST", "/api/nonexistent"),
            ("DELETE", "/api/nonexistent"),
            ("POST", "/v1/nonexistent"),
            ("GET", "/v1beta/nonexistent"),
        ):
            r = client.request(method, path)
            assert r.status_code == 404, f"{method} {path} returned {r.status_code}: {r.text}"
            assert "application/json" in r.headers.get("content-type", "")
            assert "<html" not in r.text.lower()

        # Existing partial-match route must still return 405 Method Not Allowed
        assert client.delete("/api/clients", headers=ADMIN_HDR).status_code == 405


def test_t5_probe_provider_with_query_params_and_patch_leg_bool_rejected(
    app_client, run_nhctl, mock_upstream
) -> None:
    prov = seed_provider_http(
        app_client,
        name="QueryProbe",
        prefix="QP",
        base_url=f"{mock_upstream.base_url}/v1?api-version=2024-06-01",
    )
    pid = extract_id(prov, "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5", max_context=128000, max_output=8192), "leg")
    cred_id = extract_id(seed_key_http(app_client, leg_id=lid, secret="sk-qp-1111"), "credential", "key")

    mock_upstream.clear()
    pr = app_client.post(f"/api/providers/{pid}/probe", json={})
    assert pr.status_code == 200 and pr.json()["ok"] is True
    last_m = mock_upstream.last_request("models")
    assert last_m is not None and last_m.raw_path == "/v1/models?api-version=2024-06-01"

    mock_upstream.clear()
    c_cp, e_cp, _, _ = run_nhctl(["provider", "probe", pid, "--json"])
    assert c_cp == 0 and e_cp is not None and e_cp["data"]["ok"] is True
    last_cli_p = mock_upstream.last_request("models")
    assert last_cli_p is not None and last_cli_p.raw_path == "/v1/models?api-version=2024-06-01"

    mock_upstream.clear()
    c_ck, e_ck, _, _ = run_nhctl(["key", "test", cred_id, "--json"])
    assert c_ck == 0 and e_ck is not None and e_ck["data"]["ok"] is True
    last_cli_k = mock_upstream.last_request("models")
    assert last_cli_k is not None and last_cli_k.raw_path == "/v1/models?api-version=2024-06-01"

    assert app_client.patch(f"/api/legs/{lid}", json={"max_context": True}).status_code == 400
    assert app_client.patch(f"/api/legs/{lid}", json={"max_output": False}).status_code == 400
    lg = next(x for x in app_client.get("/api/routing/catalog").json()["legs"] if x["id"] == lid)
    assert lg["max_context"] == 128000 and lg["allow_context_up_to"] == 128000 and lg["max_output"] == 8192


def test_t5_sse_ticket_expiry_and_concurrent_disconnect_keepalive(isolated_env) -> None:
    from fastapi.testclient import TestClient
    from app.main import create_app

    app = create_app(db_path=isolated_env.db_path)
    with TestClient(app) as client:
        app.state.sse_tickets._ttl = 0.05
        app.state.sse_hub._keepalive_sec = 0.05

        t_exp = client.post("/api/sse/ticket", headers=ADMIN_HDR, json={}).json()["ticket"]
        time.sleep(0.08)
        assert client.get(f"/api/events?ticket={t_exp}").status_code == 401

        t1 = client.post("/api/sse/ticket", headers=ADMIN_HDR, json={}).json()["ticket"]
        t2 = client.post("/api/sse/ticket", headers=ADMIN_HDR, json={}).json()["ticket"]

        async def _sse_keepalive_and_disconnect() -> None:
            def _make_sub(ticket: str):
                chunks: list[str] = []
                disc = asyncio.Event()
                scope = {
                    "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
                    "path": "/api/events", "raw_path": b"/api/events", "query_string": f"ticket={ticket}".encode("utf-8"),
                    "headers": [], "client": ("127.0.0.1", 50011), "server": ("127.0.0.1", 8000), "app": app,
                }
                async def receive() -> dict[str, Any]:
                    await disc.wait()
                    return {"type": "http.disconnect"}
                async def send(msg: dict[str, Any]) -> None:
                    if msg["type"] == "http.response.body" and (b := msg.get("body")):
                        chunks.append(b.decode("utf-8"))
                return chunks, disc, asyncio.create_task(app(scope, receive, send))

            c1, d1, task1 = _make_sub(t1)
            c2, d2, task2 = _make_sub(t2)
            try:
                for _ in range(60):
                    if any("connected" in x for x in c1) and any("connected" in x for x in c2) and any(": keep-alive" in x for x in c2):
                        break
                    await asyncio.sleep(0.02)
                assert any("connected" in x for x in c1)
                assert any("connected" in x for x in c2)
                assert any(": keep-alive" in x for x in c2)

                d1.set()
                await asyncio.wait_for(task1, timeout=2.0)

                sent = app.state.sse_hub.broadcast("request_logged", {"request_id": "req-t5-ka", "status_code": 200})
                assert sent == 1
                for _ in range(40):
                    if any("req-t5-ka" in x for x in c2):
                        break
                    await asyncio.sleep(0.02)
                assert any("event: request_logged" in x and "req-t5-ka" in x for x in c2)
            finally:
                d1.set()
                d2.set()
                await asyncio.gather(task1, task2, return_exceptions=True)

        asyncio.run(_sse_keepalive_and_disconnect())


def test_t5_rc08_stream_to_nonstream_mid_stream_truncation_failover(app_client, mock_upstream) -> None:
    prov = seed_provider_http(app_client, name="Rc08Trunc", prefix="R8", base_url=mock_upstream.base_url, protocol="openai_responses")
    pid = extract_id(prov, "provider")
    l1 = extract_id(
        seed_leg_http(
            app_client,
            provider_id=pid,
            model_id="gpt-5",
            protocol_capabilities={"origin_protocol": "openai_responses", "require_stream_for_responses": True},
        ),
        "leg",
    )
    p2 = seed_provider_http(app_client, name="Rc08Fallback", prefix="R2", base_url=mock_upstream.base_url, protocol="openai")
    l2 = extract_id(seed_leg_http(app_client, provider_id=extract_id(p2, "provider"), model_id="gpt-4o"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-r8-1")
    seed_key_http(app_client, leg_id=l2, secret="sk-r8-2")

    commit_routing_ops_http(
        app_client,
        ops=[
            ("create_template", {"id": "tpl-rc08-t", "name": "Rc08TruncChain"}),
            ("add_leg", {"template_id": "tpl-rc08-t", "leg_id": l1}),
            ("add_leg", {"template_id": "tpl-rc08-t", "leg_id": l2}),
        ],
    )
    cli = seed_client_http(app_client, name="Rc08TruncCli", text_tool_template="tpl-rc08-t")

    # Leg 1 sends partial SSE without response.completed -> EOF truncation (2 attempts for standard 1 retry) -> failover to Leg 2
    trunc_spec = {
        "sse_chunks": [
            b'event: response.created\ndata: {"type":"response.created","response":{"id":"resp_trunc","model":"gpt-5"}}\n\n',
            b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","delta":"half"}\n\n',
        ]
    }
    mock_upstream.enqueue("openai_responses", trunc_spec)
    mock_upstream.enqueue("openai_responses", trunc_spec)
    mock_upstream.enqueue(
        "openai",
        {"json_body": {"id": "cmpl-r8-ok", "model": "gpt-4o", "choices": [{"index": 0, "message": {"role": "assistant", "content": "full-from-leg2"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8}}},
    )

    r = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {cli['token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": False},
    )
    assert r.status_code == 200, r.text
    assert r.json()["choices"][0]["message"]["content"] == "full-from-leg2"
    assert app_client.get("/health").json()["active_streams"] == 0

    req_id = app_client.get("/api/logs/requests?page=1&page_size=5").json()["items"][0]["request_id"]
    det = app_client.get(f"/api/logs/requests/{req_id}").json()
    assert det["outcome_category"] == "recovered"
    assert len(det["attempts"]) == 3


def test_t5_live_sse_post_byte_timeout_emits_error_and_shields_single_log(live_daemon, mock_upstream) -> None:
    base_url, _port = live_daemon
    with httpx.Client(base_url=base_url, headers={"Origin": base_url}, trust_env=False, timeout=10.0) as hc:
        prov = seed_provider_http(hc, name="LiveSseFail", prefix="LS", base_url=mock_upstream.base_url)
        pid = extract_id(prov, "provider")
        l1 = extract_id(seed_leg_http(hc, provider_id=pid, model_id="gpt-5"), "leg")
        l2 = extract_id(seed_leg_http(hc, provider_id=pid, model_id="gpt-5-mini"), "leg")
        seed_key_http(hc, leg_id=l1, secret="sk-ls-1")
        seed_key_http(hc, leg_id=l2, secret="sk-ls-2")
        commit_routing_ops_http(
            hc,
            ops=[
                ("create_template", {"id": "tpl-ls", "name": "LiveSseChain"}),
                ("add_leg", {"template_id": "tpl-ls", "leg_id": l1}),
                ("add_leg", {"template_id": "tpl-ls", "leg_id": l2}),
            ],
        )
        cli = seed_client_http(hc, name="LiveSseCli", text_tool_template="tpl-ls")

        mock_upstream.clear()
        mock_upstream.enqueue(
            "openai",
            {
                "sse_chunks": [
                    b'data: {"id":"cmpl-1","object":"chat.completion.chunk","model":"gpt-5","choices":[{"index":0,"delta":{"content":"first-part"},"finish_reason":null}]}\n\n',
                ]
            },
        )
        with hc.stream(
            "POST",
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {cli['token']}"},
            json={"model": "gpt-5", "stream": True, "messages": [{"role": "user", "content": "hi"}]},
        ) as sse:
            assert sse.status_code == 200
            raw = sse.read().decode("utf-8")

        assert "first-part" in raw
        assert '"error"' in raw
        assert "[DONE]" not in raw
        assert len(mock_upstream.requests) == 1
        assert hc.get("/health").json()["active_streams"] == 0

        logs = hc.get("/api/logs/requests?page=1&page_size=10").json()
        assert logs["total"] == 1
        it = logs["items"][0]
        assert it["outcome_category"] == "final_error"
        assert it["status_code"] == 502
        assert it["cost_vnd"] == 0.0


def test_t5_upstream_duplicate_x_request_id_normalized_and_bridge_pool_loop_reset(
    isolated_env, mock_upstream
) -> None:
    from fastapi.testclient import TestClient
    from app.main import create_app

    app = create_app(db_path=isolated_env.db_path)

    # First lifespan run: seed route and send proxy request where upstream returns foreign X-Request-Id
    with TestClient(app) as client:
        client.headers.update(ADMIN_HDR)
        seeded = seed_proxy_route_http(client, mock_upstream, client_name="ReqIdCli", template_name="ReqIdTpl")
        mock_upstream.enqueue(
            "openai",
            {
                "headers": {"X-Request-Id": "up-foreign-id"},
                "json_body": {"id": "c-xid", "model": "gpt-5", "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}},
            },
        )
        r = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {seeded['client_token']}"},
            json={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": False},
        )
        assert r.status_code == 200
        x_ids = [v for k, v in r.headers.raw if k.lower() == b"x-request-id"]
        assert len(x_ids) == 1 and x_ids[0].startswith(b"req-")
        req_id = x_ids[0].decode("ascii")
        db_req = client.get(f"/api/logs/requests/{req_id}")
        assert db_req.status_code == 200 and db_req.json()["request_id"] == req_id

    # Second lifespan run on a new event loop: pool re-init must cleanly close/replace prior loop's client
    with TestClient(create_app(db_path=isolated_env.db_path)) as client2:
        r2 = client2.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {seeded['client_token']}"},
            json={"model": "gpt-5", "messages": [{"role": "user", "content": "hi-2"}], "stream": False},
        )
        assert r2.status_code == 200
