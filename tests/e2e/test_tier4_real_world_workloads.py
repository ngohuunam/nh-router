"""Tier 4 Opaque-Box E2E Tests: Real-World Application Workloads.

Covers >=6 realistic multi-step end-to-end workloads:
1. Coding Agent session switching 4 protocols mid-session with tools, caching, streaming & turn cost tracking.
2. Studio ⌘K NL Assistant workflow (`ask` -> `simulate` -> `commit` w/o `draft_revision` -> proxy -> dashboard -> `undo`).
3. Multi-key `429` cooldown (`cooldown_key(15)` -> `next_key`) -> `5xx` `next_leg` failover -> cooldown expiry/recovery & billing audit.
4. CLI Automation Pipeline (`nhctl provider/leg/key/client` -> `draft apply --commit` -> proxy -> `logs tag` -> `logs export --format jsonl` -> zero secret leak).
5. Multi-modal 4-slot client routing (`TEXT_TOOL`, `VISION`, `IMAGE`, `VIDEO`) including unassigned slot 422 & gate skip.
6. Zero-downtime credential & client token rotation (`rotate-token`, `key add/test/reveal/delete`, `Cache-Control: no-store`, `409` delete guard).
"""
from __future__ import annotations

import json
import time
from typing import Any

from tests.e2e.conftest import (
    collect_sse_text,
    extract_id,
    seed_client_http,
    seed_key_http,
    seed_leg_http,
    seed_provider_http,
    seed_proxy_route_http,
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


# ===========================================================================
# Workload 1: Multi-Turn Coding Agent Session Across All 4 Client Protocols
# ===========================================================================


def test_tier4_workload1_coding_agent_session_switches_4_protocols_mid_session(
    app_client, mock_upstream
) -> None:
    pricing = {"currency": "USD", "input_per_1m": 3.0, "cached_per_1m": 0.3, "output_per_1m": 15.0, "flat_per_request_vnd": 0.0}
    prov = extract_id(
        seed_provider_http(
            app_client,
            name="UnifiedOpenAI",
            prefix="U",
            base_url=mock_upstream.base_url,
            protocol="openai",
            protocol_capabilities={"origin_protocol": "openai"},
        ),
        "provider",
    )
    leg = extract_id(
        seed_leg_http(
            app_client,
            provider_id=prov,
            leg_id="U-1",
            model_id="gpt-5",
            pricing=pricing,
            protocol_capabilities={"origin_protocol": "openai"},
        ),
        "leg",
    )
    seed_key_http(app_client, leg_id=leg, secret="sk-workload1-unified")

    st = app_client.get("/api/routing/state").json()
    did = app_client.post("/api/routing/drafts", json={"base_version": st["version"]}).json()["draft_id"]
    tid = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "AgentSessionTpl"}}).json()["template_id"]
    op = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": leg}}).json()
    app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": st["version"], "draft_revision": op["draft_revision"], "summary": "Workload 1 route"},
    )
    client = seed_client_http(app_client, name="CodingAgent", text_tool_template=tid)
    tok = client["token"]
    session_id = "sess-coding-agent-42"

    # Turn 1: Claude Code -> /v1/messages (streaming SSE + tool call + prompt cache)
    mock_upstream.enqueue(
        "openai",
        {
            "text": "",
            "tool_calls": [{"id": "call_read_1", "name": "read_file", "args": {"path": "README.md"}}],
            "usage": {"prompt_tokens": 200, "cached_tokens": 120, "completion_tokens": 30},
        },
    )
    with app_client.stream(
        "POST",
        "/v1/messages",
        headers={"x-api-key": tok, "anthropic-version": "2023-06-01", "X-Session-Id": session_id},
        json={
            "model": "claude-sonnet-4",
            "max_tokens": 512,
            "stream": True,
            "tools": [
                {
                    "name": "read_file",
                    "description": "Read a file",
                    "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
                }
            ],
            "messages": [{"role": "user", "content": [{"type": "text", "text": "Inspect README.md"}]}],
        },
    ) as r_claude:
        assert r_claude.status_code == 200
        raw_claude = "".join(r_claude.iter_text())
    assert "read_file" in raw_claude and "message_stop" in raw_claude

    # Turn 2: Cursor -> /v1/chat/completions (non-stream + tool call + prompt cache)
    mock_upstream.enqueue(
        "openai",
        {
            "text": "",
            "tool_calls": [{"id": "call_grep_2", "name": "search_code", "args": {"query": "routing"}}],
            "usage": {"prompt_tokens": 300, "cached_tokens": 180, "completion_tokens": 40},
        },
    )
    r_cursor = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {tok}", "X-Session-Id": session_id},
        json={
            "model": "gpt-5",
            "stream": False,
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "search_code",
                        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}},
                    },
                }
            ],
            "messages": [{"role": "user", "content": "Search routing logic"}],
        },
    )
    assert r_cursor.status_code == 200, r_cursor.text
    c_body = r_cursor.json()
    assert c_body["choices"][0]["message"]["tool_calls"][0]["function"]["name"] == "search_code"
    assert c_body["usage"]["total_tokens"] == 340  # RC12: 300 + 40

    # Turn 3: Codex -> /v1/responses (streaming SSE + tool call + reasoning/cache)
    mock_upstream.enqueue(
        "openai",
        {
            "text": "",
            "tool_calls": [{"id": "call_patch_3", "name": "apply_patch", "args": {"file": "main.py"}}],
            "usage": {"prompt_tokens": 400, "cached_tokens": 250, "completion_tokens": 50, "reasoning_tokens": 15},
        },
    )
    with app_client.stream(
        "POST",
        "/v1/responses",
        headers={"Authorization": f"Bearer {tok}", "X-Session-Id": session_id},
        json={
            "model": "gpt-5",
            "store": False,
            "stream": True,
            "tools": [
                {
                    "type": "function",
                    "name": "apply_patch",
                    "parameters": {"type": "object", "properties": {"file": {"type": "string"}}},
                    "strict": False,
                }
            ],
            "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Patch main.py"}]}],
        },
    ) as r_codex:
        assert r_codex.status_code == 200
        raw_codex = "".join(r_codex.iter_text())
    assert "apply_patch" in raw_codex and "response.completed" in raw_codex

    # Turn 4: Gemini CLI -> /v1beta/models/...:streamGenerateContent?alt=sse
    mock_upstream.enqueue(
        "openai",
        {
            "text": "All 4 protocol turns finished cleanly.",
            "usage": {"prompt_tokens": 500, "cached_tokens": 300, "completion_tokens": 20},
        },
    )
    with app_client.stream(
        "POST",
        "/v1beta/models/gemini-2.5-pro:streamGenerateContent?alt=sse",
        headers={"x-goog-api-key": tok, "X-Session-Id": session_id},
        json={"contents": [{"role": "user", "parts": [{"text": "Summarize changes"}]}]},
    ) as r_gemini:
        assert r_gemini.status_code == 200
        raw_gemini = "".join(r_gemini.iter_text())
    assert "All 4 protocol turns finished cleanly." in collect_sse_text(raw_gemini) and '"STOP"' in raw_gemini

    # Verify RC01 session preservation + RC12 turn cost aggregation in /api/logs/turns
    turns_resp = app_client.get("/api/logs/turns?page=1&page_size=25")
    assert turns_resp.status_code == 200, turns_resp.text
    turns_data = turns_resp.json()
    session_turns = [t for t in turns_data["items"] if t["session_id"] == session_id]
    assert len(session_turns) >= 1, f"Expected turns for {session_id}, got {turns_data['items']}"

    total_turn_reqs = sum(int(t["request_count"]) for t in session_turns)
    total_turn_in = sum(int(t["input_tokens"]) for t in session_turns)
    total_turn_cached = sum(int(t["cached_tokens"]) for t in session_turns)
    total_turn_out = sum(int(t["output_tokens"]) for t in session_turns)
    total_turn_cost = sum(float(t["cost_vnd"]) for t in session_turns)

    assert total_turn_reqs == 4
    assert total_turn_in == 1400  # 200 + 300 + 400 + 500
    assert total_turn_cached == 850  # 120 + 180 + 250 + 300
    assert total_turn_out == 140  # 30 + 40 + 50 + 20
    assert total_turn_cost > 0

    t0 = session_turns[0]
    children = app_client.get(f"/api/logs/turns/{t0['session_id']}/{t0['turn_id']}/requests?offset=0&limit=10").json()
    assert children["turn_totals"]["cnt"] >= 1 and len(children["items"]) >= 1


# ===========================================================================
# Workload 2: Studio ⌘K NL Assistant -> Simulate -> Commit -> Proxy -> Undo
# ===========================================================================


def test_tier4_workload2_studio_cmdk_nl_assistant_simulate_commit_proxy_undo(
    app_client, mock_upstream
) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="openai",
        model_id="gpt-5",
        client_name="CmdkStudioUser",
        template_name="BaseTpl",
    )

    # Baseline live proxy traffic
    mock_upstream.enqueue("openai", {"text": "baseline-ok", "usage": {"prompt_tokens": 50, "cached_tokens": 10, "completion_tokens": 15}})
    r0 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "before cmdk"}], "stream": False},
    )
    assert r0.status_code == 200 and r0.json()["choices"][0]["message"]["content"] == "baseline-ok"

    # 1. Studio ⌘K NL Ask creates a draft_proposal
    ask = app_client.post("/api/assistant/ask", json={"prompt": "tạo template mới tên FastLane từ BaseTpl"})
    assert ask.status_code == 200, ask.text
    prop = ask.json()
    assert prop["kind"] == "draft_proposal", prop
    draft_id = prop["draft_id"]
    base_ver = prop["base_version"]
    assert isinstance(prop.get("validation"), dict) and isinstance(prop.get("diff"), dict)

    # 2. Simulate by client name (exact UI flow)
    sim = app_client.post(
        f"/api/routing/drafts/{draft_id}/simulate",
        json={"client": "CmdkStudioUser", "request_type": "TEXT_TOOL"},
    )
    assert sim.status_code == 200, sim.text
    assert sim.json()["final_status"] == 200

    # 3. ui_admin commits ⌘K proposal omitting `draft_revision`
    commit = app_client.post(
        f"/api/routing/drafts/{draft_id}/commit",
        json={"base_version": base_ver, "summary": "Apply ⌘K FastLane"},
    )
    assert commit.status_code == 200, commit.text
    st_after = app_client.get("/api/routing/state").json()
    assert st_after["version"] == base_ver + 1
    assert any(t["name"] == "FastLane" for t in st_after["templates"])

    # 4. Live proxy traffic + Dashboard KPIs
    mock_upstream.enqueue("openai", {"text": "post-cmdk-ok", "usage": {"prompt_tokens": 80, "cached_tokens": 40, "completion_tokens": 20}})
    r1 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "after cmdk"}], "stream": False},
    )
    assert r1.status_code == 200

    dash = app_client.get("/api/dashboard/metrics?window_seconds=86400").json()
    assert dash["kpis"]["cache_hit"]["total_requests"] >= 2
    assert len(dash["recent_versions"]) >= 2

    # 5. Undo rollback -> FastLane removed, version increments, live proxy still 200
    undo = app_client.post("/api/routing/undo", json={})
    assert undo.status_code == 200, undo.text
    st_undone = app_client.get("/api/routing/state").json()
    assert st_undone["version"] == base_ver + 2
    assert all(t["name"] != "FastLane" for t in st_undone["templates"])

    mock_upstream.enqueue("openai", {"text": "after-undo-ok"})
    r2 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "after undo"}], "stream": False},
    )
    assert r2.status_code == 200 and r2.json()["choices"][0]["message"]["content"] == "after-undo-ok"


# ===========================================================================
# Workload 3: Multi-Key 429 Cooldown -> 5xx Failover -> Cooldown Recovery & Billing
# ===========================================================================


def test_tier4_workload3_multi_key_429_cooldown_5xx_failover_and_recovery(
    app_client, mock_upstream
) -> None:
    pricing = {"currency": "USD", "input_per_1m": 2.0, "cached_per_1m": 0.2, "output_per_1m": 10.0, "flat_per_request_vnd": 0.0}
    p1 = extract_id(seed_provider_http(app_client, name="MultiKeyP1", prefix="M", base_url=mock_upstream.base_url, protocol="openai"), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="MK-1", model_id="gpt-5", pricing=pricing), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="MK-2", model_id="gpt-5-mini", pricing=pricing), "leg")
    l_short = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="MK-Short", model_id="gpt-5", pricing=pricing), "leg")

    seed_key_http(app_client, leg_id=l1, secret="sk-mk1-primary-1111", label="MK1-A")
    seed_key_http(app_client, leg_id=l1, secret="sk-mk1-second-2222", label="MK1-B")
    seed_key_http(app_client, leg_id=l2, secret="sk-mk2-backup-3333", label="MK2-A")
    seed_key_http(app_client, leg_id=l_short, secret="sk-short-cd-4444", label="ShortCD")

    st = app_client.get("/api/routing/state").json()
    did = app_client.post("/api/routing/drafts", json={"base_version": st["version"]}).json()["draft_id"]
    t_main = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "MultiKeyMain"}}).json()["template_id"]
    app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": t_main, "leg_id": l1}})
    app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": t_main, "leg_id": l2}})
    # cooldown_key(15) -> next_key -> next_leg on 429; next_leg on 5xx
    app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={
            "tool": "set_error_script",
            "args": {
                "leg_id": l1,
                "preset": "custom",
                "rules": {
                    "429": [{"action": "cooldown_key", "seconds": 15}, {"action": "next_key"}, {"action": "next_leg"}],
                    "5xx": [{"action": "next_leg"}],
                    "timeout": [{"action": "next_leg"}],
                    "stream_error": [{"action": "stop"}],
                    "key_exhausted": [{"action": "mark_key_dead"}, {"action": "next_key"}, {"action": "next_leg"}],
                    "4xx": [{"action": "stop"}],
                },
            },
        },
    )

    t_short = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "ShortCooldownTpl"}}).json()["template_id"]
    app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": t_short, "leg_id": l_short}})
    op_end = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={
            "tool": "set_error_script",
            "args": {
                "leg_id": l_short,
                "preset": "custom",
                "rules": {
                    "429": [{"action": "cooldown_key", "seconds": 1}, {"action": "next_key"}, {"action": "next_leg"}],
                    "5xx": [{"action": "next_leg"}],
                    "timeout": [{"action": "next_leg"}],
                    "stream_error": [{"action": "stop"}],
                    "key_exhausted": [{"action": "mark_key_dead"}, {"action": "next_key"}, {"action": "next_leg"}],
                    "4xx": [{"action": "stop"}],
                },
            },
        },
    ).json()
    app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": st["version"], "draft_revision": op_end["draft_revision"], "summary": "Workload 3 multi-key scripts"},
    )

    c_main = seed_client_http(app_client, name="MKMainClient", text_tool_template=t_main)
    c_short = seed_client_http(app_client, name="MKShortClient", text_tool_template=t_short)

    # Part A: MK-1 Key1 gets 429 -> cooldown(15s) -> next_key MK-1 Key2 -> Key2 gets 500 -> next_leg -> MK-2 succeeds
    mock_upstream.enqueue("openai", {"status_code": 429}, org_key="sk-mk1-primary-1111")
    mock_upstream.enqueue("openai", {"status_code": 500}, org_key="sk-mk1-second-2222")
    mock_upstream.enqueue(
        "openai",
        {"text": "mk2-recovered-ok", "usage": {"prompt_tokens": 500, "cached_tokens": 200, "completion_tokens": 100}},
        org_key="sk-mk2-backup-3333",
    )

    r1 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {c_main['token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "multi-key failover"}], "stream": False},
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["choices"][0]["message"]["content"] == "mk2-recovered-ok"

    # Immediate 2nd request must skip cooled MK1-A (sk-mk1-primary-1111) and start directly with MK1-B
    mock_upstream.clear()
    mock_upstream.enqueue("openai", {"text": "mk1-second-key-direct"}, org_key="sk-mk1-second-2222")
    r2 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {c_main['token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "skip cooled key"}], "stream": False},
    )
    assert r2.status_code == 200, r2.text
    assert all(req.org_key != "sk-mk1-primary-1111" for req in mock_upstream.requests)
    assert mock_upstream.requests[0].org_key == "sk-mk1-second-2222"

    # Audit attempt-level billing on request 1
    reqs = app_client.get("/api/logs/requests?page=1&page_size=25").json()["items"]
    r1_log = next(x for x in reqs if x["total_tokens"] == 600)
    detail = app_client.get(f"/api/logs/requests/{r1_log['request_id']}").json()
    attempts = detail["attempts"]
    assert [a["status_code"] for a in attempts] == [429, 500, 200]
    assert attempts[0]["cost_vnd"] == 0 or attempts[0]["cost_vnd"] == 0.0
    assert attempts[2]["cost_vnd"] > 0
    assert "sk-mk1-primary-1111" not in json.dumps(detail)

    # Part B: 1s cooldown expiry & recovery on MK-Short
    mock_upstream.clear()
    mock_upstream.enqueue("openai", {"status_code": 429}, org_key="sk-short-cd-4444")
    r_cd = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {c_short['token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "trigger short cd"}], "stream": False},
    )
    assert r_cd.status_code in (429, 502)

    time.sleep(1.25)
    mock_upstream.enqueue("openai", {"text": "cooldown-expired-recovered"}, org_key="sk-short-cd-4444")
    r_rec = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {c_short['token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "after cooldown expiry"}], "stream": False},
    )
    assert r_rec.status_code == 200, r_rec.text
    assert r_rec.json()["choices"][0]["message"]["content"] == "cooldown-expired-recovered"


# ===========================================================================
# Workload 4: CLI Automation Pipeline + Tag + Export (Zero Secret Leak)
# ===========================================================================


def test_tier4_workload4_cli_automation_pipeline_tag_export_zero_secrets(
    app_client, run_nhctl, isolated_env, mock_upstream
) -> None:
    secret_a = "sk-auto-secret-alpha-9191"
    secret_b = "sk-auto-secret-beta-8282"

    _assert_cli_ok(
        *run_nhctl(
            [
                "provider",
                "add",
                "--id",
                "prov-auto",
                "--name",
                "AutoProv",
                "--prefix",
                "A",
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
    _assert_cli_ok(*run_nhctl(["leg", "add", "--id", "Auto-1", "--provider", "prov-auto", "--name", "Auto-1", "--model", "gpt-5", "--json"]))
    _assert_cli_ok(*run_nhctl(["leg", "add", "--id", "Auto-2", "--provider", "prov-auto", "--name", "Auto-2", "--model", "gpt-5-mini", "--json"]))
    _assert_cli_ok(*run_nhctl(["key", "add", "--leg", "Auto-1", "--type", "api_key", "--label", "Alpha", "--secret", secret_a, "--json"]))
    _assert_cli_ok(*run_nhctl(["key", "add", "--leg", "Auto-2", "--type", "api_key", "--label", "Beta", "--secret", secret_b, "--json"]))

    v0 = int(_assert_cli_ok(*run_nhctl(["state", "show", "--json"]))["data"]["version"])
    d0 = _assert_cli_ok(*run_nhctl(["draft", "create", "--base-version", str(v0), "--json"]))["data"]
    _assert_cli_ok(*run_nhctl(["draft", "template", "create", d0["draft_id"], "--id", "tpl-auto", "--name", "AutoTpl", "--json"]))
    _assert_cli_ok(*run_nhctl(["draft", "leg", "add", d0["draft_id"], "--template", "tpl-auto", "--leg", "Auto-1", "--json"]))
    _assert_cli_ok(*run_nhctl(["draft", "commit", d0["draft_id"], "--base-version", str(v0), "--summary", "Init AutoTpl", "--json"]))

    c_env = _assert_cli_ok(*run_nhctl(["client", "add", "--name", "AutoBot", "--template", "tpl-auto", "--json"]))["data"]
    client_token = c_env["token"] if "token" in c_env else c_env["client"]["token"]

    # Batch plan adds Auto-2 + sets standard error script on Auto-1
    plan_file = isolated_env.tmp_path / "auto_pipeline.json"
    plan_file.write_text(
        json.dumps(
            {
                "summary": "CLI pipeline failover setup",
                "ops": [
                    {"tool": "add_leg", "args": {"template_id": "tpl-auto", "leg_id": "Auto-2", "pos": 1}},
                    {"tool": "set_attribute", "args": {"leg_id": "Auto-1", "attr": "max_context", "value": 128000}},
                    {
                        "tool": "set_error_script",
                        "args": {"leg_id": "Auto-1", "preset": "custom", "rules": [{"on": "5xx", "action": "next_leg"}]},
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    _assert_cli_ok(*run_nhctl(["draft", "apply", "-f", str(plan_file), "--commit", "--json"]))

    # Reload TestClient snapshot and send live proxy traffic (failover Auto-1 -> Auto-2)
    reload_res = app_client.post("/api/internal/reload-snapshot", headers={"X-Daemon-Token": isolated_env.daemon_token}, json={})
    assert reload_res.status_code == 200, reload_res.text
    mock_upstream.script_responses(
        "openai",
        [
            {"status_code": 500, "json_body": {"error": {"message": f"Upstream failed with key {secret_a}"}}},
            {"text": "auto-2-served-ok"},
        ],
    )
    r_live = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {client_token}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "run pipeline"}], "stream": False},
    )
    assert r_live.status_code == 200, r_live.text

    # CLI logs inspection, tagging, and JSONL export
    logs_env = _assert_cli_ok(*run_nhctl(["logs", "requests", "--limit", "10", "--json"]))
    items = logs_env["data"]["items"]
    assert len(items) >= 1
    req_id = items[0]["request_id"]

    _assert_cli_ok(*run_nhctl(["logs", "tag", req_id, "--tag", "ci-pipeline", "--json"]))
    show_env = _assert_cli_ok(*run_nhctl(["logs", "show", req_id, "--json"]))
    exp_cli = _assert_cli_ok(*run_nhctl(["logs", "export", "--format", "jsonl", "--view", "requests", "--json"]))
    cat_env = _assert_cli_ok(*run_nhctl(["catalog", "list", "--json"]))

    # Also verify raw HTTP JSONL export
    exp_http = app_client.get("/api/logs/export?format=jsonl&view=requests")
    assert exp_http.status_code == 200
    jsonl_lines = [json.loads(line) for line in exp_http.text.splitlines() if line.strip()]
    assert len(jsonl_lines) >= 1
    assert "ci-pipeline" in exp_http.text or "ci-pipeline" in json.dumps(show_env["data"])

    combined_surface = "\n".join(
        [
            json.dumps(cat_env),
            json.dumps(logs_env),
            json.dumps(show_env),
            json.dumps(exp_cli),
            exp_http.text,
        ]
    )
    for secret in (secret_a, secret_b, client_token):
        assert secret not in combined_surface, f"Plaintext secret {secret!r} leaked in CLI/logs/export surface!"


# ===========================================================================
# Workload 5: Multi-Modal 4-Slot Routing (TEXT_TOOL, VISION, IMAGE, VIDEO)
# ===========================================================================


def test_tier4_workload5_multimodal_4_slot_routing_vision_image_video(
    app_client, mock_upstream
) -> None:
    prov = extract_id(seed_provider_http(app_client, name="MMProv", prefix="M", base_url=mock_upstream.base_url, protocol="openai"), "provider")
    leg_txt = extract_id(
        seed_leg_http(
            app_client,
            provider_id=prov,
            leg_id="MM-Text",
            model_id="gpt-5-text",
            capabilities={
                "TEXT": {"supported": True, "mode": "allow"},
                "TOOL": {"supported": True, "mode": "allow"},
                "VISION": {"supported": False, "mode": "block"},
                "IMAGE": {"supported": False, "mode": "block"},
                "VIDEO": {"supported": False, "mode": "block"},
            },
        ),
        "leg",
    )
    leg_vis = extract_id(
        seed_leg_http(
            app_client,
            provider_id=prov,
            leg_id="MM-Vision",
            model_id="gpt-5-vision",
            capabilities={
                "TEXT": {"supported": True, "mode": "allow"},
                "TOOL": {"supported": True, "mode": "allow"},
                "VISION": {"supported": True, "mode": "allow"},
                "IMAGE": {"supported": False, "mode": "block"},
                "VIDEO": {"supported": False, "mode": "block"},
            },
        ),
        "leg",
    )
    leg_media = extract_id(
        seed_leg_http(
            app_client,
            provider_id=prov,
            leg_id="MM-Media",
            model_id="gpt-image-1",
            capabilities={
                "TEXT": {"supported": False, "mode": "block"},
                "TOOL": {"supported": False, "mode": "block"},
                "VISION": {"supported": False, "mode": "block"},
                "IMAGE": {"supported": True, "mode": "allow"},
                "VIDEO": {"supported": True, "mode": "allow"},
            },
        ),
        "leg",
    )
    seed_key_http(app_client, leg_id=leg_txt, secret="sk-mm-text-1111")
    seed_key_http(app_client, leg_id=leg_vis, secret="sk-mm-vision-2222")
    seed_key_http(app_client, leg_id=leg_media, secret="sk-mm-media-3333")

    st = app_client.get("/api/routing/state").json()
    did = app_client.post("/api/routing/drafts", json={"base_version": st["version"]}).json()["draft_id"]
    tpl_chat = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "MMChat"}}).json()["template_id"]
    app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tpl_chat, "leg_id": leg_txt}})
    app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tpl_chat, "leg_id": leg_vis}})
    tpl_media = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "MMMedia"}}).json()["template_id"]
    op = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tpl_media, "leg_id": leg_media}}).json()
    app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": st["version"], "draft_revision": op["draft_revision"], "summary": "MM templates"},
    )

    client = seed_client_http(app_client, name="MultiModalClient", text_tool_template=tpl_chat)
    tok = client["token"]

    # Assign VISION -> tpl_chat, leaving IMAGE and VIDEO unassigned
    v1 = app_client.get("/api/routing/state").json()["version"]
    d1 = app_client.post("/api/routing/drafts", json={"base_version": v1}).json()["draft_id"]
    op1 = app_client.post(
        f"/api/routing/drafts/{d1}/ops",
        json={"tool": "assign_template", "args": {"client_id": client["id"], "type": "VISION", "template": tpl_chat}},
    ).json()
    app_client.post(
        f"/api/routing/drafts/{d1}/commit",
        json={"base_version": v1, "draft_revision": op1["draft_revision"], "summary": "Assign VISION slot"},
    )

    # 1. TEXT_TOOL routes to MM-Text
    mock_upstream.enqueue("openai", {"text": "text-slot-ok"})
    r_txt = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {tok}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "plain text"}], "stream": False},
    )
    assert r_txt.status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-mm-text-1111"

    # 2. VISION skips MM-Text (VISION blocked) and routes to MM-Vision
    mock_upstream.enqueue("openai", {"text": "vision-slot-ok"})
    r_vis = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "model": "gpt-5",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "What is in this photo?"},
                        {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgo="}},
                    ],
                }
            ],
            "stream": False,
        },
    )
    assert r_vis.status_code == 200, r_vis.text
    assert mock_upstream.last_request("openai").org_key == "sk-mm-vision-2222"

    # 3. Unassigned IMAGE slot returns 422 without hitting upstream
    before_reqs = len(mock_upstream.requests)
    r_img_unassigned = app_client.post(
        "/v1/images/generations",
        headers={"Authorization": f"Bearer {tok}"},
        json={"model": "gpt-image-1", "prompt": "a cobalt router", "n": 1},
    )
    assert r_img_unassigned.status_code == 422, r_img_unassigned.text
    assert len(mock_upstream.requests) == before_reqs

    # 4. Assign IMAGE & VIDEO slots -> JSON passthrough succeeds 200
    v2 = app_client.get("/api/routing/state").json()["version"]
    d2 = app_client.post("/api/routing/drafts", json={"base_version": v2}).json()["draft_id"]
    app_client.post(
        f"/api/routing/drafts/{d2}/ops",
        json={"tool": "assign_template", "args": {"client_id": client["id"], "type": "IMAGE", "template": tpl_media}},
    )
    op2 = app_client.post(
        f"/api/routing/drafts/{d2}/ops",
        json={"tool": "assign_template", "args": {"client_id": client["id"], "type": "VIDEO", "template": tpl_media}},
    ).json()
    app_client.post(
        f"/api/routing/drafts/{d2}/commit",
        json={"base_version": v2, "draft_revision": op2["draft_revision"], "summary": "Assign IMAGE & VIDEO slots"},
    )

    r_img = app_client.post(
        "/v1/images/generations",
        headers={"Authorization": f"Bearer {tok}"},
        json={"model": "gpt-image-1", "prompt": "a cobalt router", "n": 1},
    )
    assert r_img.status_code == 200, r_img.text
    assert r_img.json()["data"][0]["url"] == "https://example.com/mock-image.png"
    assert mock_upstream.last_request("images").org_key == "sk-mm-media-3333"

    r_vid = app_client.post(
        "/v1/videos/generations",
        headers={"Authorization": f"Bearer {tok}"},
        json={"model": "sora-2", "prompt": "packets flowing"},
    )
    assert r_vid.status_code == 200, r_vid.text
    assert r_vid.json()["data"][0]["url"] == "https://example.com/mock-video.mp4"
    assert mock_upstream.last_request("videos").org_key == "sk-mm-media-3333"


# ===========================================================================
# Workload 6: Zero-Downtime Credential & Client Token Rotation + Delete Guard
# ===========================================================================


def test_tier4_workload6_zero_downtime_credential_and_client_token_rotation(
    app_client, mock_upstream
) -> None:
    old_secret = "sk-rot-old-secret-1111"
    new_secret = "sk-rot-new-secret-2222"

    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="openai",
        model_id="gpt-5",
        client_name="RotationClient",
        template_name="RotationTpl",
        secret=old_secret,
    )
    cid = seeded["client_id"]
    leg_id = seeded["leg_id"]
    old_cred_id = seeded["cred_id"]
    tok1 = seeded["client_token"]

    # 1. Baseline call with tok1 + old_secret
    mock_upstream.set_default("openai", text="rot-ok")
    assert (
        app_client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {tok1}"},
            json={"model": "gpt-5", "messages": [{"role": "user", "content": "before rotation"}], "stream": False},
        ).status_code
        == 200
    )
    assert mock_upstream.last_request("openai").org_key == old_secret

    # 2. Zero-downtime upstream key rotation: add -> test -> reveal (no-store) -> delete old
    add_k = seed_key_http(app_client, leg_id=leg_id, secret=new_secret, label="RotatedNew")
    new_cred_id = extract_id(add_k, "credential", "key")

    t_resp = app_client.post(f"/api/keys/{new_cred_id}/test", json={})
    assert t_resp.status_code == 200 and t_resp.json()["ok"] is True, t_resp.text

    rev_resp = app_client.post(f"/api/keys/{new_cred_id}/reveal", json={"confirmed": True})
    assert rev_resp.status_code == 200, rev_resp.text
    assert rev_resp.json()["secret"] == new_secret
    assert "no-store" in rev_resp.headers.get("cache-control", "").lower()

    del_old_k = app_client.delete(f"/api/keys/{old_cred_id}")
    assert del_old_k.status_code == 200, del_old_k.text

    # Proxy continues with zero downtime using new_secret
    r_after_key = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {tok1}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "after key rotation"}], "stream": False},
    )
    assert r_after_key.status_code == 200, r_after_key.text
    assert mock_upstream.last_request("openai").org_key == new_secret

    # 3. Client token rotation: old token immediately 401, new token immediately 200
    rot = app_client.post(f"/api/clients/{cid}/rotate-token", json={})
    assert rot.status_code == 200, rot.text
    tok2 = next(c for c in app_client.get("/api/clients").json()["clients"] if c["id"] == cid)["token"]
    assert tok2 != tok1

    assert (
        app_client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {tok1}"},
            json={"model": "gpt-5", "messages": [{"role": "user", "content": "old token"}], "stream": False},
        ).status_code
        == 401
    )
    assert app_client.get("/v1/models", headers={"Authorization": f"Bearer {tok1}"}).status_code == 401

    assert (
        app_client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {tok2}"},
            json={"model": "gpt-5", "messages": [{"role": "user", "content": "new token"}], "stream": False},
        ).status_code
        == 200
    )

    # 4. Enabled client delete returns 409 until disabled
    assert app_client.delete(f"/api/clients/{cid}").status_code == 409
    assert app_client.patch(f"/api/clients/{cid}", json={"enabled": False}).status_code == 200

    # Disabled client rejected on proxy, then delete succeeds 200
    assert (
        app_client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {tok2}"},
            json={"model": "gpt-5", "messages": [{"role": "user", "content": "disabled"}], "stream": False},
        ).status_code
        in (401, 403)
    )
    assert app_client.delete(f"/api/clients/{cid}").status_code == 200
    assert all(c["id"] != cid for c in app_client.get("/api/clients").json()["clients"])
