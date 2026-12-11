"""Tests for L4b_http/http_routing."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L0_foundation.principal_auth import SseTicketStore
from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential,
    create_client,
    create_leg,
    create_provider,
)
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotStore
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4b_http.http_health_sse import SseHub, router as health_router
from app.atoms.L4b_http.http_routing import router as routing_router

HDR = {"Origin": "http://127.0.0.1:8000"}


def _seed_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[FastAPI, Path, SnapshotStore, SseHub, dict[str, Any]]:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    monkeypatch.delenv("NH_AGENT_TOKEN", raising=False)
    db_path = tmp_path / "test_routing.db"
    init_database(db_path)

    with transaction(db_path) as tx:
        p1 = create_provider(tx, {"id": "prov-oa", "name": "OpenAI", "protocol": "openai", "base_url": "https://api.openai.com/v1", "prefix": "OA", "auth_mode": "api_key", "billing_mode": "topup"})
        l1 = create_leg(tx, {"id": "leg-oa-1", "provider_id": p1["id"], "name": "OA-4o", "model_id": "gpt-4o", "max_context": 128000, "allow_context_up_to": 128000, "max_output": 16384, "allow_output_up_to": 16384})
        l2 = create_leg(tx, {"id": "leg-oa-2", "provider_id": p1["id"], "name": "OA-mini", "model_id": "gpt-4o-mini", "max_context": 128000, "allow_context_up_to": 128000, "max_output": 16384, "allow_output_up_to": 16384})
        add_leg_credential(tx, l1["id"], {"id": "cred-1", "label": "k1", "secret": "sk-test-secret-1111111111"})
        add_leg_credential(tx, l2["id"], {"id": "cred-2", "label": "k2", "secret": "sk-test-secret-2222222222"})
        tx.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-main', 'Main Chain', 0, 1.0, 1.0)")
        tx.execute("INSERT INTO template_legs (template_id, leg_id, position) VALUES ('tpl-main', 'leg-oa-1', 0), ('tpl-main', 'leg-oa-2', 1)")
        c1 = create_client(tx, {"id": "cli-cc", "name": "Claude Code", "text_tool_template": "tpl-main", "token": "sk-client-test-token-12345"})
        c2 = create_client(tx, {"id": "cli-off", "name": "Disabled Client", "text_tool_template": "tpl-main", "enabled": False, "token": "sk-client-off-token-99999"})

    store = SnapshotStore()
    store.refresh_snapshot_from_db(db_path, force=True)
    hub = SseHub(keepalive_sec=1.0)
    app = FastAPI()
    app.state.db_path = db_path
    app.state.snapshot_cache = store
    app.state.sse_hub = hub
    app.state.sse_tickets = SseTicketStore()
    app.include_router(health_router)
    app.include_router(routing_router)
    return app, db_path, store, hub, {"client_id": c1["id"], "client_token": c1["token"], "disabled_id": c2["id"]}


def test_routing_state_and_draft_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _, _, info = _seed_app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        st_res = client.get("/api/routing/state")
        assert st_res.status_code == 200
        st = st_res.json()
        assert st["version"] == 1
        assert len(st["templates"]) == 1 and st["templates"][0]["id"] == "tpl-main"
        assert len(st["legs"]) == 2
        assert any(c["id"] == info["client_id"] for c in st["clients"])

        filtered = client.get("/api/routing/state", params={"template_id": "tpl-main"})
        assert filtered.status_code == 200
        assert len(filtered.json()["templates"]) == 1

        # Stale base_version -> 409
        assert client.post("/api/routing/drafts", headers=HDR, json={"base_version": 99}).status_code == 409
        # Invalid bool/float base_version -> 400
        assert client.post("/api/routing/drafts", headers=HDR, json={"base_version": True}).status_code == 400
        assert client.post("/api/routing/drafts", headers=HDR, json={"base_version": 1.5}).status_code == 400

        dr = client.post("/api/routing/drafts", headers=HDR, json={})
        assert dr.status_code == 200
        draft = dr.json()
        did = draft["draft_id"]
        assert draft["base_version"] == 1 and draft["draft_revision"] == 1

        df = client.get(f"/api/routing/drafts/{did}/diff")
        assert df.status_code == 200
        assert df.json()["changes_count"] == 0

        del_r = client.delete(f"/api/routing/drafts/{did}", headers=HDR)
        assert del_r.status_code == 200
        assert del_r.json()["status"] == "discarded"

        # Discarded draft reuse -> 409; missing draft -> 404
        assert client.get(f"/api/routing/drafts/{did}/diff").status_code == 409
        assert client.post(f"/api/routing/drafts/{did}/validate", headers=HDR).status_code == 409
        assert client.get("/api/routing/drafts/draft-does-not-exist/diff").status_code == 404


def test_draft_ops_aliases_create_clone_assign_attr_and_error_script(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _, _, info = _seed_app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        did = client.post("/api/routing/drafts", headers=HDR, json={}).json()["draft_id"]

        # create_template
        c_res = client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "create_template", "args": {"name": "EmptyRoute", "id": "tpl-empty"}})
        assert c_res.status_code == 200
        c_data = c_res.json()
        assert c_data["template_id"] == "tpl-empty"
        assert c_data["template"]["id"] == "tpl-empty"
        assert c_data["draft_revision"] == 2

        # clone_template with both from_template and source/new_id
        cl1 = client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "clone_template", "args": {"from_template": "tpl-main", "name": "Fast Clone", "id": "tpl-fast"}})
        assert cl1.status_code == 200 and cl1.json()["template"]["leg_ids"] == ["leg-oa-1", "leg-oa-2"]
        cl2 = client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "clone_template", "args": {"source": "Main Chain", "new_id": "tpl-fast-2", "name": "Fast Clone 2"}})
        assert cl2.status_code == 200 and cl2.json()["template_id"] == "tpl-fast-2"

        # assign_template UI aliases & Agent aliases + TEXT_TOOL=null rejection (400)
        asg1 = client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "assign_template", "args": {"client_id": info["client_id"], "type": "VISION", "template": "tpl-fast"}})
        assert asg1.status_code == 200 and asg1.json()["template_id"] == "tpl-fast"
        asg2 = client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "assign_template", "args": {"client": "Claude Code", "request_type": "IMAGE", "template_id": None}})
        assert asg2.status_code == 200 and asg2.json()["template_id"] is None
        bad_tt = client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "assign_template", "args": {"client_id": info["client_id"], "type": "TEXT_TOOL", "template": None}})
        assert bad_tt.status_code == 400

        # set_attribute & set_error_script (dict & list)
        sa = client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "set_attribute", "args": {"leg_id": "leg-oa-1", "attr": "VISION", "value": "block"}})
        assert sa.status_code == 200
        es1 = client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "set_error_script", "args": {"leg_id": "leg-oa-1", "preset": "custom", "rules": [{"on": "5xx", "action": "retry", "times": 1, "then": "next_leg"}]}})
        assert es1.status_code == 200
        es2 = client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "set_error_script", "args": {"leg": "leg-oa-2", "preset": "standard", "rules_json": {"5xx": [{"action": "next_leg"}]}}})
        assert es2.status_code == 200

        # Invalid tool / invalid args -> 400/403
        assert client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": ""}).status_code == 400
        assert client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "unknown_op"}).status_code == 403


def test_validate_and_simulate_aliases_failures_and_ascii_arrow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _, _, info = _seed_app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        did = client.post("/api/routing/drafts", headers=HDR, json={}).json()["draft_id"]

        val = client.post(f"/api/routing/drafts/{did}/validate", headers=HDR)
        assert val.status_code == 200
        assert val.json() == {"valid": True, "errors": [], "warnings": []}

        # Simulate by client name, client_id, template name, template_id + simulated_failures
        s_cli = client.post(f"/api/routing/drafts/{did}/simulate", headers=HDR, json={"client": "Claude Code", "type": "TEXT_TOOL"})
        assert s_cli.status_code == 200 and s_cli.json()["final_status"] == 200

        s_fail = client.post(
            f"/api/routing/drafts/{did}/simulate",
            headers=HDR,
            json={
                "client_id": info["client_id"],
                "request_type": "TEXT_TOOL",
                "context_tokens": 1000,
                "max_output": 512,
                "simulated_failures": [{"leg_id": "leg-oa-1", "error_class": "5xx", "repeat": 2}],
            },
        )
        assert s_fail.status_code == 200
        sf = s_fail.json()
        assert sf["final_status"] == 200
        assert sf["outcome_category"] == "recovered"
        assert sf["leg_id"] == "leg-oa-2"
        assert " -> " in sf["path_summary"]

        s_tpl = client.post(f"/api/routing/drafts/{did}/simulate", headers=HDR, json={"template": "Main Chain"})
        assert s_tpl.status_code == 200 and s_tpl.json()["template_id"] == "tpl-main"

        # Missing target -> 400; unknown target -> 404; invalid int -> 400
        assert client.post(f"/api/routing/drafts/{did}/simulate", headers=HDR, json={}).status_code == 400
        assert client.post(f"/api/routing/drafts/{did}/simulate", headers=HDR, json={"template_id": "tpl-missing"}).status_code == 404
        assert client.post(f"/api/routing/drafts/{did}/simulate", headers=HDR, json={"template_id": "tpl-main", "context_tokens": True}).status_code == 400

        # Closed draft -> 409
        client.delete(f"/api/routing/drafts/{did}", headers=HDR)
        assert client.post(f"/api/routing/drafts/{did}/simulate", headers=HDR, json={"template_id": "tpl-main"}).status_code == 409


def test_commit_cmdk_optional_revision_strict_mismatch_and_undo_sse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path, store, hub, _ = _seed_app(tmp_path, monkeypatch)

    async def _listen_commit() -> list[tuple[str, dict[str, Any]]]:
        agen = hub.stream_events({})
        await anext(agen)  # connected
        events: list[tuple[str, dict[str, Any]]] = []

        def _do_http() -> None:
            with TestClient(app) as client:
                did = client.post("/api/routing/drafts", headers=HDR, json={}).json()["draft_id"]
                client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "create_template", "args": {"id": "tpl-v2", "name": "V2 Chain"}})
                client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "add_leg", "args": {"template_id": "tpl-v2", "leg_id": "leg-oa-1"}})

                # Wrong draft_revision -> 409; stale base_version -> 409
                assert client.post(f"/api/routing/drafts/{did}/commit", headers=HDR, json={"base_version": 1, "draft_revision": 999}).status_code == 409
                assert client.post(f"/api/routing/drafts/{did}/commit", headers=HDR, json={"base_version": 99}).status_code == 409

                # ui_admin omitting draft_revision (⌘K style) succeeds
                cm = client.post(f"/api/routing/drafts/{did}/commit", headers=HDR, json={"base_version": 1, "summary": "Add V2 Chain"})
                assert cm.status_code == 200
                assert cm.json()["version"] == 2
                assert store.get_current_snapshot().version == 2

                # Undo back to v1
                un = client.post("/api/routing/undo", headers=HDR, json={})
                assert un.status_code == 200
                assert un.json()["version"] == 3 and un.json()["target_version"] == 1
                assert store.get_current_snapshot().version == 3

        await asyncio.to_thread(_do_http)
        for _ in range(2):
            raw = (await asyncio.wait_for(anext(agen), timeout=2.0)).decode("utf-8")
            ev_name = raw.splitlines()[0].removeprefix("event: ").strip()
            import json as _json
            ev_data = _json.loads(raw.splitlines()[1].removeprefix("data: "))
            events.append((ev_name, ev_data))
        await agen.aclose()
        return events

    events = asyncio.run(_listen_commit())
    assert [e[0] for e in events] == ["routing_committed", "routing_committed"]
    assert events[0][1]["routing_version"] == 2
    assert events[1][1]["routing_version"] == 3

    from app.atoms.L1_persistence.repo_logs_diagnostics import query_system_events
    from app.atoms.L1_persistence.sqlite_tx import read_transaction

    with read_transaction(db_path) as rx:
        aud = query_system_events(rx, event_code="NH_CTRL_MUTATION")
    actions = {it["details"]["action"] for it in aud["items"]}
    assert {"create_draft", "draft_op:create_template", "commit_draft", "undo_version"} <= actions

    # Undo at v1 (fresh DB) -> 404
    app2, _, _, _, _ = _seed_app(tmp_path / "fresh", monkeypatch)
    with TestClient(app2) as c2:
        assert c2.post("/api/routing/undo", headers=HDR, json={}).status_code == 404


def test_assistant_ask_three_kinds_and_cmdk_commit_handoff(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, store, _, _ = _seed_app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        assert client.post("/api/assistant/ask", headers=HDR, json={"prompt": "   "}).status_code == 400

        q_res = client.post("/api/assistant/ask", headers=HDR, json={"prompt": "trạng thái hiện tại có bao nhiêu template?"})
        assert q_res.status_code == 200 and q_res.json()["kind"] == "query_answer"

        c_res = client.post("/api/assistant/ask", headers=HDR, json={"prompt": "commit ngay lập tức"})
        assert c_res.status_code == 200 and c_res.json()["kind"] == "clarification"

        p_res = client.post("/api/assistant/ask", headers=HDR, json={"prompt": "tạo template mới tên FastCmdK từ Main Chain"})
        assert p_res.status_code == 200
        prop = p_res.json()
        assert prop["kind"] == "draft_proposal"
        did = prop["draft_id"]

        # ui_admin simulates & commits assistant:cmdk draft without draft_revision
        sim = client.post(f"/api/routing/drafts/{did}/simulate", headers=HDR, json={"template": "FastCmdK"})
        assert sim.status_code == 200 and sim.json()["final_status"] == 200

        cm = client.post(f"/api/routing/drafts/{did}/commit", headers=HDR, json={"base_version": prop["base_version"], "summary": "via ⌘K"})
        assert cm.status_code == 200
        assert store.get_current_snapshot().version == 2


def test_agent_tool_gateway_auth_isolation_22_tools_strict_commit_and_sse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, store, hub, info = _seed_app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        # Reject proxy bearer, x-api-key, x-goog-api-key, cross-origin Origin, non-loopback
        assert client.post("/api/agent/tool", headers={"Authorization": f"Bearer {info['client_token']}"}, json={"tool": "get_route_state"}).status_code == 403
        assert client.post("/api/agent/tool", headers={"x-api-key": "sk-ant-abc"}, json={"tool": "get_route_state"}).status_code == 403
        assert client.post("/api/agent/tool", headers={"x-goog-api-key": "AIzaFake"}, json={"tool": "get_route_state"}).status_code == 403
        assert client.post("/api/agent/tool", headers={"Origin": "https://evil.example"}, json={"tool": "get_route_state"}).status_code == 403

        # Denied privileged tools & unknown tools -> 403
        for forbidden in ("reveal_key", "reveal", "catalog_mutate", "client_mutate", "nonexistent_tool"):
            assert client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:e2e"}, json={"tool": forbidden}).status_code == 403

        # Works without Origin and with/without X-Agent-Id, on both /api/agent/tool and /api/agent/tools
        assert client.post("/api/agent/tool", json={"tool": "get_route_state"}).status_code == 200
        assert client.post("/api/agent/tools", headers={"X-Agent-Id": "agent:a1"}, json={"tool": "list_catalog"}).status_code == 200
        assert client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:a1"}, json={"tool": "get_leg_stats", "args": {"leg_id": "leg-oa-1", "window": "1h"}}).status_code == 200

        # Draft workflow by agent:a1 + cross-agent isolation against agent:a2
        dr = client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:a1"}, json={"tool": "create_draft", "args": {"base_version": 1}})
        assert dr.status_code == 200
        did, rev = dr.json()["draft_id"], dr.json()["draft_revision"]

        # Cross-agent access -> 403
        assert client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:a2"}, json={"tool": "validate", "args": {"draft_id": did}}).status_code == 403

        # Apply draft ops across all 22-tool categories
        ops = [
            ("create_template", {"draft_id": did, "id": "tpl-ag", "name": "Agent Route"}),
            ("clone_template", {"draft_id": did, "source": "tpl-main", "new_id": "tpl-ag-2", "name": "Agent Clone"}),
            ("rename_template", {"draft_id": did, "template_id": "tpl-ag", "name": "Agent Route Renamed"}),
            ("reorder_templates", {"draft_id": did, "template_ids": ["tpl-ag", "tpl-ag-2", "tpl-main"]}),
            ("add_leg", {"draft_id": did, "template_id": "tpl-ag", "leg_id": "leg-oa-1"}),
            ("add_leg", {"draft_id": did, "template_id": "tpl-ag", "leg_id": "leg-oa-2"}),
            ("move_leg", {"draft_id": did, "template_id": "tpl-ag", "leg_id": "leg-oa-2", "to_index": 0}),
            ("remove_leg", {"draft_id": did, "template_id": "tpl-ag-2", "leg_id": "leg-oa-2"}),
            ("assign_template", {"draft_id": did, "client_id": info["client_id"], "request_type": "VISION", "template_id": "tpl-ag"}),
            ("stage_client_changes", {"draft_id": did, "client_id": info["disabled_id"], "delete": True}),
            ("set_attribute", {"draft_id": did, "leg_id": "leg-oa-1", "attr": "IMAGE", "value": "block"}),
            ("set_error_script", {"draft_id": did, "leg_id": "leg-oa-1", "preset": "standard"}),
            ("delete_template", {"draft_id": did, "template_id": "tpl-ag-2"}),
        ]
        for tool_name, args in ops:
            r = client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:a1"}, json={"tool": tool_name, "args": args})
            assert r.status_code == 200, f"{tool_name} failed: {r.text}"
            rev = r.json()["draft_revision"]

        assert client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:a1"}, json={"tool": "validate", "args": {"draft_id": did}}).status_code == 200
        assert client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:a1"}, json={"tool": "simulate", "args": {"draft_id": did, "template_id": "tpl-ag"}}).status_code == 200
        assert client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:a1"}, json={"tool": "diff", "args": {"draft_id": did}}).status_code == 200

        # Strict draft_revision required for external_agent -> 409 if omitted
        assert client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:a1"}, json={"tool": "commit", "args": {"draft_id": did, "base_version": 1}}).status_code == 409
        cm = client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:a1"}, json={"tool": "commit", "args": {"draft_id": did, "base_version": 1, "draft_revision": rev, "summary": "agent commit"}})
        assert cm.status_code == 200 and cm.json()["version"] == 2
        assert store.get_current_snapshot().version == 2

        # Discard flow
        did2 = client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:a1"}, json={"tool": "create_draft"}).json()["draft_id"]
        assert client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:a1"}, json={"tool": "discard_draft", "args": {"draft_id": did2}}).status_code == 200

        # Undo via agent
        un = client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:a1"}, json={"tool": "undo_version", "args": {}})
        assert un.status_code == 200 and un.json()["version"] == 3

    # NH_AGENT_TOKEN enforcement (including non-ASCII header safety)
    monkeypatch.setenv("NH_AGENT_TOKEN", "secret-agent-tok")
    with TestClient(app) as client:
        assert client.post("/api/agent/tool", json={"tool": "get_route_state"}).status_code == 403
        assert client.post("/api/agent/tool", headers={"X-Agent-Token": "wrong"}, json={"tool": "get_route_state"}).status_code == 403
        assert client.post("/api/agent/tool", headers={"X-Agent-Token": "secret-agent-tok", "X-Agent-Id": "agent:tok"}, json={"tool": "get_route_state"}).status_code == 200


def test_ui_admin_csrf_and_blocked_headers_on_routing_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _, _, info = _seed_app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        # Missing Origin / cross-origin Origin / blocked headers -> 403
        assert client.post("/api/routing/drafts", json={}).status_code == 403
        assert client.post("/api/routing/drafts", headers={"Origin": "https://evil.example"}, json={}).status_code == 403
        assert client.post("/api/assistant/ask", headers={**HDR, "X-Agent-Id": "agent:ext"}, json={"prompt": "status"}).status_code == 403
        assert client.get("/api/routing/state", headers={**HDR, "Authorization": f"Bearer {info['client_token']}"}).status_code == 403

    monkeypatch.setenv("NH_ADMIN_TOKEN", "admin-tok-xyz")
    with TestClient(app) as client:
        assert client.get("/api/routing/state", headers=HDR).status_code == 403
        assert client.get("/api/routing/state", headers={"X-Admin-Token": "admin-tok-xyz"}).status_code == 200


def test_agent_reserved_x_agent_id_blocked_and_leg_stats_and_simulate_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _, _, _, _ = _seed_app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        ui_did = client.post("/api/routing/drafts", headers=HDR, json={}).json()["draft_id"]
        prop = client.post("/api/assistant/ask", headers=HDR, json={"prompt": "tạo template mới tên CmdkDraft từ Main Chain"}).json()
        cmdk_did = prop["draft_id"]

        for bad_actor in ("ui:local", "UI:local", "ui:admin", "assistant:cmdk", "cli:local", "client:cli-cc", "daemon:reload", "system:root", "ui_admin"):
            r_val = client.post("/api/agent/tool", headers={"X-Agent-Id": bad_actor}, json={"tool": "validate", "args": {"draft_id": ui_did}})
            assert r_val.status_code == 403, f"{bad_actor} should be 403, got {r_val.status_code}"
            r_cm = client.post("/api/agent/tool", headers={"X-Agent-Id": bad_actor}, json={"tool": "commit", "args": {"draft_id": cmdk_did, "base_version": 1, "draft_revision": 1}})
            assert r_cm.status_code == 403

        # get_leg_stats rejects float, Infinity, and decimal strings with 400 (never 200 or 500)
        for bad_win in (1.5, 1.0, "1.5", 0, -10, True):
            r_stat = client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:ok"}, json={"tool": "get_leg_stats", "args": {"leg_id": "leg-oa-1", "window_seconds": bad_win}})
            assert r_stat.status_code == 400, f"window_seconds={bad_win!r} -> {r_stat.status_code}"
        r_inf = client.post(
            "/api/agent/tool",
            headers={"X-Agent-Id": "agent:ok", "content-type": "application/json"},
            content=b'{"tool":"get_leg_stats","args":{"leg_id":"leg-oa-1","window_seconds":Infinity}}',
        )
        assert r_inf.status_code == 400

        # simulate rejects negative context_tokens, negative/bool max_output, and invalid simulated_failures
        for bad_sim in (
            {"template_id": "tpl-main", "estimated_context_tokens": -1},
            {"template_id": "tpl-main", "requested_max_output": True},
            {"template_id": "tpl-main", "requested_max_output": -5},
            {"template_id": "tpl-main", "simulated_failures": "not-a-list"},
            {"template_id": "tpl-main", "simulated_failures": [123]},
            {"template_id": "tpl-main", "simulated_failures": [{"leg_id": "leg-oa-1", "repeat": True}]},
            {"template_id": "tpl-main", "simulated_failures": [{"leg_id": "leg-oa-1", "repeat": 0}]},
            {"template_id": "tpl-main", "simulated_failures": [{"leg_id": "leg-oa-1", "repeat": 1.5}]},
        ):
            r_sim = client.post(f"/api/routing/drafts/{ui_did}/simulate", headers=HDR, json=bad_sim)
            assert r_sim.status_code == 400, f"{bad_sim!r} -> {r_sim.status_code} {r_sim.text}"

    # Reserved X-Agent-Id must still be rejected with NH_AGENT_TOKEN set
    monkeypatch.setenv("NH_AGENT_TOKEN", "ag-secret")
    with TestClient(app) as client:
        r_tok = client.post("/api/agent/tool", headers={"X-Agent-Token": "ag-secret", "X-Agent-Id": "ui:admin"}, json={"tool": "get_route_state"})
        assert r_tok.status_code == 403


def test_http_simulate_forwards_requested_model_and_allows_max_output_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _, _, _ = _seed_app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        did = client.post("/api/routing/drafts", headers=HDR, json={}).json()["draft_id"]
        sim = client.post(
            f"/api/routing/drafts/{did}/simulate",
            headers=HDR,
            json={"template_id": "tpl-main", "requested_model": "gpt-4o-mini", "requested_max_output": 0},
        )
        assert sim.status_code == 200, sim.text
        assert sim.json()["leg_id"] == "leg-oa-2"


def test_m7_r1_routing_strict_bool_optional_strings_and_post_commit_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _, store, _, _ = _seed_app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        did = client.post("/api/routing/drafts", headers=HDR, json={}).json()["draft_id"]

        # Bug 5: strict has_tool parsing in simulate ("false" -> False, "maybe" -> 400)
        assert client.post(f"/api/routing/drafts/{did}/simulate", headers=HDR, json={"template_id": "tpl-main", "has_tool": "maybe"}).status_code == 400
        sim_false = client.post(f"/api/routing/drafts/{did}/simulate", headers=HDR, json={"template_id": "tpl-main", "has_tool": "false"})
        assert sim_false.status_code == 200

        # Imp #10: non-string optional string args rejected with 400
        assert client.post(f"/api/routing/drafts/{did}/commit", headers=HDR, json={"base_version": 1, "summary": 123}).status_code == 400
        assert client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:s"}, json={"tool": "get_route_state", "args": {"template_id": 123}}).status_code == 400
        assert client.post("/api/agent/tool", headers={"X-Agent-Id": "agent:s"}, json={"tool": "create_draft", "args": {"draft_id": ["x"]}}).status_code == 400

        # Bug 10: commit + undo publish snapshot cleanly once after commit (version advances sequentially)
        client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "create_template", "args": {"id": "tpl-r10", "name": "R10"}})
        client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "add_leg", "args": {"template_id": "tpl-r10", "leg_id": "leg-oa-1"}})
        cm = client.post(f"/api/routing/drafts/{did}/commit", headers=HDR, json={"base_version": 1, "summary": "ok"})
        assert cm.status_code == 200 and store.get_current_snapshot().version == 2
        un = client.post("/api/routing/undo", headers=HDR, json={"target_version": 1})
        assert un.status_code == 200 and store.get_current_snapshot().version == 3


def test_http_routing_live_simulate_hooks_subchains_and_turn_limit_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, db_path, _, _, _ = _seed_app(tmp_path, monkeypatch)
    with transaction(db_path) as tx:
        from app.atoms.L1_persistence.repo_catalog_clients import update_leg

        update_leg(tx, "leg-oa-1", {"max_requests_per_turn": 3, "turn_limit_scope": "session"})

    with TestClient(app) as client:
        # Live POST /api/routing/simulate
        r_live = client.post(
            "/api/routing/simulate",
            headers=HDR,
            json={"template_id": "tpl-main", "turn_request_count": 2, "turn_limit_scope": "session"},
        )
        assert r_live.status_code == 200 and r_live.json()["leg_id"] == "leg-oa-2"
        assert client.post(
            "/api/routing/simulate",
            headers=HDR,
            json={"template_id": "tpl-main", "turn_limit_scope": "global"},
        ).status_code == 400

        # Draft hook + subchain via /ops + simulate
        did = client.post("/api/routing/drafts", headers=HDR, json={}).json()["draft_id"]
        assert client.post(
            f"/api/routing/drafts/{did}/ops",
            headers=HDR,
            json={"tool": "create_template", "args": {"id": "tpl-par", "name": "Parent"}},
        ).status_code == 200
        assert client.post(
            f"/api/routing/drafts/{did}/ops",
            headers=HDR,
            json={
                "tool": "set_attribute",
                "args": {
                    "template_id": "tpl-par",
                    "attr": "items",
                    "value": [
                        {"type": "hook", "hook_type": "override_ua", "id": "hk-1", "ua_mode": "override", "user_agent": "SimHook/1.0"},
                        {"type": "template", "template_id": "tpl-main"},
                    ],
                },
            },
        ).status_code == 200
        r_dsim = client.post(
            f"/api/routing/drafts/{did}/simulate",
            headers=HDR,
            json={"template_id": "tpl-par", "turn_request_count": 0, "turn_limit_scope": "session"},
        )
        assert r_dsim.status_code == 200 and r_dsim.json()["leg_id"] == "leg-oa-1"


@pytest.mark.parametrize("mode,expected_leg", [("allow", "leg-oa-1"), ("block", "leg-oa-2")])
def test_time_lock_http_draft_commit_snapshot_roundtrip(tmp_path, monkeypatch, mode, expected_leg) -> None:
    app, _, store, _, _ = _seed_app(tmp_path, monkeypatch)
    windows = [{"start_hour": 0, "end_hour": 24, "tz_offset": 7}]
    hook = {"type": "hook", "id": "clock-http", "hook_type": "time_lock", "mode": mode, "time_windows": windows}
    with TestClient(app) as client:
        draft = client.post("/api/routing/drafts", headers=HDR, json={}).json()
        did = draft["draft_id"]
        result = client.post(
            f"/api/routing/drafts/{did}/ops", headers=HDR,
            json={"tool": "set_attribute", "args": {
                "template_id": "tpl-main", "attr": "items", "value": [hook,
                    {"type": "leg", "leg_id": "leg-oa-1"}, {"type": "leg", "leg_id": "leg-oa-2"}],
            }},
        )
        assert result.status_code == 200, result.text
        validation = client.post(f"/api/routing/drafts/{did}/validate", headers=HDR)
        assert validation.status_code == 200 and validation.json()["valid"], validation.text
        sim = client.post(f"/api/routing/drafts/{did}/simulate", headers=HDR,
                          json={"template_id": "tpl-main", "request_type": "TEXT_TOOL"})
        assert sim.status_code == 200 and sim.json()["leg_id"] == expected_leg, sim.text
        committed = client.post(f"/api/routing/drafts/{did}/commit", headers=HDR, json={
            "base_version": draft["base_version"], "draft_revision": result.json()["draft_revision"],
            "summary": "Time lock HTTP contract",
        })
        assert committed.status_code == 200, committed.text
        template = next(t for t in client.get("/api/routing/state").json()["templates"] if t["id"] == "tpl-main")
        assert template["items"][0] == hook
        frozen_hook = dict(store.get_current_snapshot().templates_by_id["tpl-main"].items[0])
        frozen_hook["time_windows"] = [dict(window) for window in frozen_hook["time_windows"]]
        assert frozen_hook == hook
        live_sim = client.post("/api/routing/simulate", headers=HDR,
                               json={"template_id": "tpl-main", "request_type": "TEXT_TOOL"})
        assert live_sim.status_code == 200 and live_sim.json()["leg_id"] == expected_leg, live_sim.text


@pytest.mark.parametrize("patch", [
    {"time_windows": []}, {"mode": "invalid"},
    {"time_windows": [{"start_hour": 9, "end_hour": 9}]},
    {"time_windows": [{"start_hour": 9, "end_hour": 11, "tz_offset": 15}]},
])
def test_time_lock_http_invalid_schedule_rejected_without_mutation(tmp_path, monkeypatch, patch) -> None:
    app, _, _, _, _ = _seed_app(tmp_path, monkeypatch)
    hook = {"type": "hook", "hook_type": "time_lock", "mode": "allow",
            "time_windows": [{"start_hour": 9, "end_hour": 11}], **patch}
    with TestClient(app) as client:
        did = client.post("/api/routing/drafts", headers=HDR, json={}).json()["draft_id"]
        result = client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={
            "tool": "set_attribute", "args": {"template_id": "tpl-main", "attr": "items", "value": [
                hook, {"type": "leg", "leg_id": "leg-oa-1"}],
            },
        })
        assert result.status_code == 400, result.text
        diff = client.get(f"/api/routing/drafts/{did}/diff").json()
        assert diff["changes_count"] == 0

