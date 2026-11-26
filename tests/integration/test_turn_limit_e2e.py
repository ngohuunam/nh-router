"""End-to-end integration tests for Per-Prompt Turn Limit (v0.4.0)."""
from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path
from typing import Any

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L0_foundation.principal_auth import build_ui_admin_context
from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential,
    create_client,
    create_leg,
    create_provider,
)
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import refresh_snapshot_from_db, reset_snapshot_store
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L1_persistence.turn_usage_tracker import reset_turn_usage_store
from app.atoms.L2_domain.draft_ops_engine import add_leg, assign_template, create_draft, create_template
from app.atoms.L2_domain.draft_verify_commit import commit_draft
from app.atoms.L3_protocol_bridge.stream_and_response_bridge import bridge_proxy_request
from app.atoms.L4a_cli.cli_runtime import EXIT_OK, run_cli
from app.atoms.L4b_http.http_catalog import router as catalog_router
from app.atoms.L4b_http.http_routing import router as routing_router


def _ok_resp(text: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "resp-ok",
            "model": "gpt-4o",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
        },
    )


def _setup_chain(
    db_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    providers: list[dict[str, Any]],
    legs: list[dict[str, Any]],
    creds: list[tuple[str, dict[str, Any]]],
) -> Any:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key_str = Fernet.generate_key().decode()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key_str)
    monkeypatch.setenv("NH_ROUTER_DB", str(db_path))
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    reset_snapshot_store()
    reset_turn_usage_store()
    init_database(db_path)
    with transaction(db_path) as conn:
        for p in providers:
            create_provider(conn, {
                "auth_mode": "api_key", "billing_mode": "topup", "protocol": "openai",
                "protocol_capabilities": {"origin_protocol": "openai"}, **p,
            })
        for lg in legs:
            create_leg(conn, {"model_id": "gpt-4o", **lg})
        for lid, c in creds:
            add_leg_credential(conn, lid, {"cred_type": "api_key", **c})
        ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")
        d = create_draft(conn, ctx)
        create_template(conn, ctx, d["draft_id"], name="Chain", id="tpl-main")
        for lg in legs:
            add_leg(conn, ctx, d["draft_id"], template_id="tpl-main", leg_id=lg["id"])
        commit_draft(conn, ctx, d["draft_id"], base_version=d["base_version"])
        create_client(conn, {"id": "cli-e2e", "name": "E2EClient", "text_tool_template": "tpl-main"})
    return refresh_snapshot_from_db(db_path, force=True)


def _call_bridge(db_path: Path, snap: Any, handler: Any, req_id: str, sid: str, tid: str) -> Any:
    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await bridge_proxy_request(
                endpoint_path="/v1/chat/completions",
                headers={"x-session-id": sid, "x-turn-id": tid},
                payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
                client=snap.clients_by_id["cli-e2e"],
                snapshot=snap,
                request_id=req_id,
                db_path=db_path,
                http_client=client,
            )

    return asyncio.run(_run())


def test_e2e_provider_shared_turn_limit_skips_sibling_leg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "e2e_prov.db"
    snap = _setup_chain(
        db_path, monkeypatch,
        providers=[
            {"id": "p1", "name": "P1", "prefix": "A", "base_url": "http://127.0.0.1:9501", "max_requests_per_turn": 4, "allow_requests_per_turn": 2},
            {"id": "p2", "name": "P2", "prefix": "B", "base_url": "http://127.0.0.1:9502"},
        ],
        legs=[
            {"id": "A-1", "provider_id": "p1", "name": "L1"},
            {"id": "A-2", "provider_id": "p1", "name": "L2Sibling"},
            {"id": "B-1", "provider_id": "p2", "name": "L3Backup"},
        ],
        creds=[
            ("A-1", {"id": "c-a1", "label": "ka1", "secret": "sk-a1-1111"}),
            ("A-2", {"id": "c-a2", "label": "ka2", "secret": "sk-a2-2222"}),
            ("B-1", {"id": "c-b1", "label": "kb1", "secret": "sk-b1-3333"}),
        ],
    )
    ports: list[int] = []

    def _h(req: httpx.Request) -> httpx.Response:
        ports.append(req.url.port or 0)
        return _ok_resp(f"port-{req.url.port}")

    r1 = _call_bridge(db_path, snap, _h, "r1", "s-p", "t-1")
    r2 = _call_bridge(db_path, snap, _h, "r2", "s-p", "t-1")
    r3 = _call_bridge(db_path, snap, _h, "r3", "s-p", "t-1")
    r4 = _call_bridge(db_path, snap, _h, "r4", "s-p", "t-2")
    assert all(r.ok for r in (r1, r2, r3, r4))
    assert ports == [9501, 9501, 9502, 9501]
    reset_turn_usage_store()


def test_e2e_credential_key_rotation_within_leg_then_backup_leg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "e2e_cred.db"
    snap = _setup_chain(
        db_path, monkeypatch,
        providers=[
            {"id": "p1", "name": "P1", "prefix": "A", "base_url": "http://127.0.0.1:9511"},
            {"id": "p2", "name": "P2", "prefix": "B", "base_url": "http://127.0.0.1:9512"},
        ],
        legs=[
            {"id": "A-1", "provider_id": "p1", "name": "L1"},
            {"id": "B-1", "provider_id": "p2", "name": "L2"},
        ],
        creds=[
            ("A-1", {"id": "c-k1", "label": "k1", "secret": "sk-key-one-1111", "max_requests_per_turn": 4, "allow_requests_per_turn": 2, "sort_order": 1}),
            ("A-1", {"id": "c-k2", "label": "k2", "secret": "sk-key-two-2222", "max_requests_per_turn": 4, "allow_requests_per_turn": 2, "sort_order": 2}),
            ("B-1", {"id": "c-b1", "label": "b1", "secret": "sk-key-bak-3333"}),
        ],
    )
    used_tokens: list[str] = []

    def _h(req: httpx.Request) -> httpx.Response:
        used_tokens.append(req.headers.get("authorization", ""))
        return _ok_resp("ok")

    for idx in range(5):
        res = _call_bridge(db_path, snap, _h, f"rk-{idx}", "s-k", "t-k1")
        assert res.ok
    assert used_tokens == [
        "Bearer sk-key-one-1111",
        "Bearer sk-key-one-1111",
        "Bearer sk-key-two-2222",
        "Bearer sk-key-two-2222",
        "Bearer sk-key-bak-3333",
    ]
    reset_turn_usage_store()


def test_e2e_reactive_turn_limit_no_cooldown_and_sqlite_hydration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "e2e_react.db"
    snap = _setup_chain(
        db_path, monkeypatch,
        providers=[
            {"id": "p1", "name": "P1", "prefix": "A", "base_url": "http://127.0.0.1:9521", "max_requests_per_turn": 10, "allow_requests_per_turn": 8, "turn_limit_error_patterns": ["custom prompt cap"]},
            {"id": "p2", "name": "P2", "prefix": "B", "base_url": "http://127.0.0.1:9522"},
        ],
        legs=[
            {"id": "A-1", "provider_id": "p1", "name": "L1"},
            {"id": "B-1", "provider_id": "p2", "name": "L2"},
        ],
        creds=[
            ("A-1", {"id": "c-a1", "label": "k1", "secret": "sk-ra-1111"}),
            ("B-1", {"id": "c-b1", "label": "b1", "secret": "sk-rb-2222"}),
        ],
    )
    ports: list[int] = []

    def _h(req: httpx.Request) -> httpx.Response:
        ports.append(req.url.port or 0)
        if req.url.port == 9521:
            return httpx.Response(400, json={"error": {"message": "Exceeded maximum number of turns for prompt"}})
        return _ok_resp("backup")

    r1 = _call_bridge(db_path, snap, _h, "rr-1", "s-r", "t-r1")
    r2 = _call_bridge(db_path, snap, _h, "rr-2", "s-r", "t-r1")
    assert r1.ok and r2.ok and ports == [9521, 9522, 9522]
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT status FROM leg_credentials WHERE id = 'c-a1'").fetchone()[0] == "active"

    # Restart simulation: new DB with leg limit allow=2, populate via proxy, wipe RAM cache, next call hydrates from SQLite
    db_hyd = tmp_path / "e2e_hyd.db"
    snap_h = _setup_chain(
        db_hyd, monkeypatch,
        providers=[
            {"id": "p1", "name": "P1", "prefix": "A", "base_url": "http://127.0.0.1:9531"},
            {"id": "p2", "name": "P2", "prefix": "B", "base_url": "http://127.0.0.1:9532"},
        ],
        legs=[
            {"id": "A-1", "provider_id": "p1", "name": "L1", "max_requests_per_turn": 4, "allow_requests_per_turn": 2},
            {"id": "B-1", "provider_id": "p2", "name": "L2"},
        ],
        creds=[
            ("A-1", {"id": "c-h1", "label": "k1", "secret": "sk-ha-1111"}),
            ("B-1", {"id": "c-h2", "label": "b1", "secret": "sk-hb-2222"}),
        ],
    )
    hyd_ports: list[int] = []
    assert _call_bridge(db_hyd, snap_h, lambda req: (hyd_ports.append(req.url.port or 0), _ok_resp("ok"))[1], "rh-1", "s-h", "t-h1").ok
    assert _call_bridge(db_hyd, snap_h, lambda req: (hyd_ports.append(req.url.port or 0), _ok_resp("ok"))[1], "rh-2", "s-h", "t-h1").ok
    reset_turn_usage_store()  # Simulate daemon restart losing RAM counter
    assert _call_bridge(db_hyd, snap_h, lambda req: (hyd_ports.append(req.url.port or 0), _ok_resp("ok"))[1], "rh-3", "s-h", "t-h1").ok
    assert hyd_ports == [9531, 9531, 9532]
    reset_turn_usage_store()


def test_e2e_http_cli_and_simulator_parity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "e2e_api_cli.db"
    _setup_chain(
        db_path, monkeypatch,
        providers=[
            {"id": "p1", "name": "P1", "prefix": "A", "base_url": "http://127.0.0.1:9541"},
            {"id": "p2", "name": "P2", "prefix": "B", "base_url": "http://127.0.0.1:9542"},
        ],
        legs=[
            {"id": "A-1", "provider_id": "p1", "name": "L1"},
            {"id": "B-1", "provider_id": "p2", "name": "L2"},
        ],
        creds=[
            ("A-1", {"id": "c-a1", "label": "k1", "secret": "sk-api-1111"}),
            ("B-1", {"id": "c-b1", "label": "b1", "secret": "sk-api-2222"}),
        ],
    )
    app = FastAPI()
    app.state.db_path = db_path
    app.include_router(catalog_router)
    app.include_router(routing_router)
    hdrs = {"Origin": "http://127.0.0.1:8000"}
    with TestClient(app) as tc:
        rp = tc.patch("/api/providers/p1", headers=hdrs, json={"max_requests_per_turn": 20, "turn_limit_error_patterns": ["cap hit"]})
        assert rp.status_code == 200 and rp.json()["allow_requests_per_turn"] == 18
        rk = tc.patch("/api/keys/c-a1", headers=hdrs, json={"max_requests_per_turn": 6})
        assert rk.status_code == 200 and rk.json()["credential"]["allow_requests_per_turn"] == 4
        did = tc.post("/api/routing/drafts", headers=hdrs, json={}).json()["draft_id"]
        sim17 = tc.post(f"/api/routing/drafts/{did}/simulate", headers=hdrs, json={"client": "cli-e2e", "turn_request_count": 3}).json()
        assert sim17["leg_id"] == "A-1"
        sim18 = tc.post(f"/api/routing/drafts/{did}/simulate", headers=hdrs, json={"client": "cli-e2e", "turn_request_count": 18}).json()
        assert sim18["leg_id"] == "B-1"

    c_sim, e_sim = run_cli(["draft", "simulate", did, "--client", "cli-e2e", "--turn-requests", "18", "--json"], emit=False)
    assert c_sim == EXIT_OK and e_sim["data"]["leg_id"] == "B-1"


def test_e2e_turn_limit_full_logging_sqlite_wire_trace_and_jsonl(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle
    from app.atoms.L1_persistence.repo_logs_query import query_turn_logs
    from app.atoms.L3_protocol_bridge.log_event_pipeline import attach_runtime_file_handlers, detach_runtime_file_handlers

    db_path = tmp_path / "e2e_tl_logs.db"
    snap = _setup_chain(
        db_path, monkeypatch,
        providers=[
            {
                "id": "p1", "name": "P1", "prefix": "A", "base_url": "http://127.0.0.1:9551",
                "turn_limit_error_patterns": ["provider cap reached"],
            },
        ],
        legs=[{"id": "A-1", "provider_id": "p1", "name": "L1"}],
        creds=[
            ("A-1", {"id": "c-k1", "label": "k1", "secret": "sk-log-one-1111", "max_requests_per_turn": 4, "allow_requests_per_turn": 1, "sort_order": 1}),
            ("A-1", {"id": "c-k2", "label": "k2", "secret": "sk-log-two-2222", "max_requests_per_turn": 4, "allow_requests_per_turn": 1, "sort_order": 2}),
        ],
    )
    main_jsonl, err_jsonl = attach_runtime_file_handlers(tmp_path, level="INFO")
    try:
        # 1) Turn t-log-1: k1 succeeds (1/1), then k2 gets skipped proactively & rotates; then upstream custom turn-limit fails on k2
        r_ok = _call_bridge(db_path, snap, lambda req: _ok_resp("first-ok"), "req-tl-1", "s-log", "t-log-1")
        assert r_ok.ok

        def _hit_cap(req: httpx.Request) -> httpx.Response:
            return httpx.Response(400, json={"error": {"message": "provider cap reached for session"}})

        r_fail = _call_bridge(db_path, snap, _hit_cap, "req-tl-2", "s-log", "t-log-1")
        assert not r_fail.ok and r_fail.status_code == 502

        # 2) All credentials exhausted for t-log-1 -> gate_blocked_all (503)
        r_gate = _call_bridge(db_path, snap, _hit_cap, "req-tl-3", "s-log", "t-log-1")
        assert not r_gate.ok and r_gate.status_code == 503 and r_gate.outcome_category == "gate_blocked_all"
    finally:
        detach_runtime_file_handlers()

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        b2 = get_request_diagnostics_bundle(conn, "req-tl-2")
        assert b2 is not None
        assert b2["request"]["final_error_class"] == "turn_limit"
        assert b2["attempts"][0]["error_class"] == "turn_limit"
        assert b2["attempts"][0]["error_code"] == "turn_limit_reached"
        codes2 = [d["event_code"] for d in b2["diagnostics"]]
        assert "NH_TURN_LIMIT_CRED_SKIPPED" in codes2
        assert "NH_TURN_LIMIT_REACTIVE" in codes2
        wt2 = next(d for d in b2["diagnostics"] if d["event_code"] == "NH_WIRE_TRACE")
        assert wt2["wire_shape"]["error_stage"]["code"] == "upstream_turn_limit"

        b3 = get_request_diagnostics_bundle(conn, "req-tl-3")
        assert b3 is not None and b3["request"]["outcome_category"] == "gate_blocked_all"
        codes3 = [d["event_code"] for d in b3["diagnostics"]]
        assert "NH_TURN_LIMIT_BLOCKED" in codes3 and "NH_GATE_BLOCKED_ALL" in codes3
        wt3 = next(d for d in b3["diagnostics"] if d["event_code"] == "NH_WIRE_TRACE")
        assert wt3["wire_shape"]["error_stage"]["code"] == "routing_turn_limit"

        turns_res = query_turn_logs(conn)
        assert "turn_limit" in turns_res["items"][0]["error_classes"]

    main_txt = main_jsonl.read_text(encoding="utf-8")
    err_txt = err_jsonl.read_text(encoding="utf-8")
    assert "NH_TURN_LIMIT_CRED_SKIPPED" in main_txt
    assert "NH_TURN_LIMIT_REACTIVE" in err_txt and "NH_TURN_LIMIT_BLOCKED" in err_txt
    reset_turn_usage_store()


def test_e2e_template_stop_on_turn_limit_returns_400_vs_failover(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.atoms.L2_domain.draft_ops_engine import set_error_script

    db_path = tmp_path / "e2e_stop_400.db"
    snap_off = _setup_chain(
        db_path, monkeypatch,
        providers=[
            {"id": "p1", "name": "P1", "prefix": "A", "base_url": "http://127.0.0.1:9561"},
            {"id": "p2", "name": "P2", "prefix": "B", "base_url": "http://127.0.0.1:9562"},
        ],
        legs=[
            {"id": "A-1", "provider_id": "p1", "name": "L1", "max_requests_per_turn": 4, "allow_requests_per_turn": 2},
            {"id": "B-1", "provider_id": "p2", "name": "L2"},
        ],
        creds=[
            ("A-1", {"id": "c-s1", "label": "k1", "secret": "sk-stop-1111"}),
            ("A-1", {"id": "c-s2", "label": "k2", "secret": "sk-stop-2222"}),
            ("B-1", {"id": "c-b1", "label": "b1", "secret": "sk-stop-3333"}),
        ],
    )
    ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")
    with transaction(db_path) as conn:
        d = create_draft(conn, ctx, base_version=snap_off.version)
        set_error_script(conn, ctx, d["draft_id"], leg_id="A-1", preset="custom", rules={"turn_limit": [{"action": "stop"}]})
        commit_draft(conn, ctx, d["draft_id"], base_version=d["base_version"])
    snap_on = refresh_snapshot_from_db(db_path, force=True)

    # 1) Proactive cap with stop_on_turn_limit=True: after 2 ok calls, 3rd returns HTTP 400 WITHOUT calling B-1
    ports_pro: list[int] = []

    def _h_pro(req: httpx.Request) -> httpx.Response:
        ports_pro.append(req.url.port or 0)
        return _ok_resp("ok")

    assert _call_bridge(db_path, snap_on, _h_pro, "sp-1", "s-pro", "t-pro-1").ok
    assert _call_bridge(db_path, snap_on, _h_pro, "sp-2", "s-pro", "t-pro-1").ok
    r_pro_400 = _call_bridge(db_path, snap_on, _h_pro, "sp-3", "s-pro", "t-pro-1")
    assert not r_pro_400.ok and r_pro_400.status_code == 400 and r_pro_400.outcome_category == "client_4xx"
    assert r_pro_400.body["error"]["code"] == "session_turn_limit_exceeded"
    assert ports_pro == [9561, 9561]  # B-1 (9562) never hit

    # New turn resets counter and succeeds again on A-1
    assert _call_bridge(db_path, snap_on, _h_pro, "sp-4", "s-pro", "t-pro-2").ok
    assert ports_pro == [9561, 9561, 9561]

    # 2) Reactive session_turn_limit_exceeded with stop_on_turn_limit=True: returns 400 immediately; next call 0ms 400
    ports_react: list[int] = []

    def _h_react(req: httpx.Request) -> httpx.Response:
        ports_react.append(req.url.port or 0)
        if req.url.port == 9561:
            return httpx.Response(400, json={"error": {"message": "Reached 105 turns", "code": "session_turn_limit_exceeded"}})
        return _ok_resp("backup")

    r_re1 = _call_bridge(db_path, snap_on, _h_react, "sr-1", "s-re", "t-re-1")
    assert not r_re1.ok and r_re1.status_code == 400 and r_re1.outcome_category == "client_4xx"
    r_re2 = _call_bridge(db_path, snap_on, _h_react, "sr-2", "s-re", "t-re-1")
    assert not r_re2.ok and r_re2.status_code == 400
    assert ports_react == [9561]  # Neither second upstream call nor B-1 (9562) was called

    # 3) Toggle OFF on same turn: marks A-1 skipped until reset and fails over to B-1!
    r_off = _call_bridge(db_path, snap_off, _h_react, "sr-3", "s-re", "t-re-1")
    assert r_off.ok and ports_react == [9561, 9562]
    reset_turn_usage_store()
