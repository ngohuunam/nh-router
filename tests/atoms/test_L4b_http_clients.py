"""Tests for L4b_http/http_clients."""
from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L0_foundation.principal_auth import SseTicketStore
from app.atoms.L1_persistence.schema_ddl import ASSISTANT_CLIENT_ID, init_database
from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotStore
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4b_http.http_clients import router as clients_router
from app.atoms.L4b_http.http_health_sse import SseHub, router as health_router

HDR = {"Origin": "http://127.0.0.1:8000"}


def _setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[FastAPI, Path, SnapshotStore]:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    db_path = tmp_path / "test_clients.db"
    init_database(db_path)
    with transaction(db_path) as tx:
        tx.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-main', 'Main Chain', 1, 1.0, 1.0)")
    store = SnapshotStore()
    store.refresh_snapshot_from_db(db_path, force=True)
    app = FastAPI()
    app.state.db_path = db_path
    app.state.snapshot_cache = store
    app.state.sse_hub = SseHub()
    app.state.sse_tickets = SseTicketStore()
    app.include_router(health_router)
    app.include_router(clients_router)
    return app, db_path, store


def test_clients_auth_and_24h_stats_enrichment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path, store = _setup(tmp_path, monkeypatch)
    with TestClient(app) as client:
        # Reject proxy bearer & agent headers even with same-origin Origin
        assert client.get("/api/clients", headers={**HDR, "Authorization": "Bearer sk-cli-abc"}).status_code == 403
        assert client.get("/api/clients", headers={**HDR, "X-Agent-Id": "agent:ext"}).status_code == 403
        # Missing CSRF Origin on POST -> 403
        assert client.post("/api/clients", json={"name": "A", "text_tool_template": "tpl-main"}).status_code == 403

        # Create by template ID and by template name alias
        rev0 = store.get_current_snapshot().catalog_rev
        c1 = client.post("/api/clients", headers=HDR, json={"name": "Claude Code", "text_tool_template": "tpl-main"})
        assert c1.status_code == 200
        cli1 = c1.json()
        assert cli1["token"].startswith("sk-client-")
        assert cli1["assignments"]["TEXT_TOOL"] == "tpl-main"
        assert store.get_current_snapshot().catalog_rev > rev0

        c2 = client.post("/api/clients", headers=HDR, json={"name": "Cursor", "template": "Main Chain"})
        assert c2.status_code == 200 and c2.json()["assignments"]["TEXT_TOOL"] == "tpl-main"

        # Validation / not found / conflict on create
        assert client.post("/api/clients", headers=HDR, json={"name": "", "text_tool_template": "tpl-main"}).status_code == 400
        assert client.post("/api/clients", headers=HDR, json={"name": "X", "text_tool_template": "missing"}).status_code == 404
        assert client.post("/api/clients", headers=HDR, json={"name": "Claude Code", "text_tool_template": "tpl-main"}).status_code == 409

        # Insert a recent request_logs row for cli1 and verify req_24h & cost_24h_vnd
        now = time.time()
        with transaction(db_path) as tx:
            tx.execute(
                "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, client_id, client_label, request_type, outcome_category, status_code, cost_vnd) "
                "VALUES ('req-1', ?, 's1', 't1', ?, 'Claude Code', 'TEXT_TOOL', 'success', 200, 321.5)",
                (now - 60, cli1["id"]),
            )

        listed = client.get("/api/clients", headers=HDR)
        assert listed.status_code == 200
        rows = {r["id"]: r for r in listed.json()["clients"]}
        assert rows[cli1["id"]]["token"] == cli1["token"]
        assert rows[cli1["id"]]["req_24h"] == 1
        assert rows[cli1["id"]]["cost_24h_vnd"] == pytest.approx(321.5)
        assert rows[cli1["id"]]["session_continuity"]["mode"] == "inherit"
        assert rows[cli1["id"]]["session_continuity"]["runtime_synced"] is True
        assert rows[c2.json()["id"]]["req_24h"] == 0


def test_clients_patch_rotate_and_delete_constraints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path, _ = _setup(tmp_path, monkeypatch)
    with TestClient(app) as client:
        cli = client.post("/api/clients", headers=HDR, json={"name": "App1", "text_tool_template": "tpl-main"}).json()
        cid, tok0 = cli["id"], cli["token"]

        # Empty / non-allowlisted PATCH -> 400
        assert client.patch(f"/api/clients/{cid}", headers=HDR, json={}).status_code == 400
        assert client.patch(f"/api/clients/{cid}", headers=HDR, json={"is_internal": True}).status_code == 400

        # Cannot delete enabled or internal client -> 409
        assert client.delete(f"/api/clients/{cid}", headers=HDR).status_code == 409
        assert client.delete(f"/api/clients/{ASSISTANT_CLIENT_ID}", headers=HDR).status_code == 409

        # Cannot disable or rename internal client -> 409
        assert client.patch(f"/api/clients/{ASSISTANT_CLIENT_ID}", headers=HDR, json={"enabled": False}).status_code == 409
        assert client.patch(f"/api/clients/{ASSISTANT_CLIENT_ID}", headers=HDR, json={"name": "Renamed"}).status_code == 409

        # Rotate token while enabled succeeds and changes token
        rot = client.post(f"/api/clients/{cid}/rotate-token", headers=HDR, json={})
        assert rot.status_code == 200
        assert rot.json()["token"] != tok0 and rot.json()["token"].startswith("sk-client-")

        # Patch name & disable -> returns decrypted token, then rotate fails 409, then delete succeeds
        pat = client.patch(f"/api/clients/{cid}", headers=HDR, json={"name": "App1-Renamed", "enabled": False})
        assert pat.status_code == 200
        assert pat.json()["name"] == "App1-Renamed"
        assert pat.json()["enabled"] is False
        assert pat.json()["token"] == rot.json()["token"]

        assert client.post(f"/api/clients/{cid}/rotate-token", headers=HDR, json={}).status_code == 409
        d_res = client.delete(f"/api/clients/{cid}", headers=HDR)
        assert d_res.status_code == 200 and d_res.json()["deleted"] is True

    from app.atoms.L1_persistence.repo_logs_diagnostics import query_system_events
    from app.atoms.L1_persistence.sqlite_tx import read_connection

    with read_connection(db_path) as rx:
        aud = query_system_events(rx, event_code="NH_CTRL_MUTATION", component="http.client")
    actions = {it["details"]["action"] for it in aud["items"]}
    assert {"create_client", "rotate_client_token", "update_client", "delete_client"} <= actions
    assert rot.json()["token"] not in str(aud)


def test_m7_r1_patch_client_strict_bool_parsing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _ = _setup(tmp_path, monkeypatch)
    with TestClient(app) as client:
        c = client.post("/api/clients", headers=HDR, json={"name": "BoolCli", "text_tool_template": "Main Chain"}).json()
        assert client.patch(f"/api/clients/{c['id']}", headers=HDR, json={"enabled": "maybe"}).status_code == 400
        pat = client.patch(f"/api/clients/{c['id']}", headers=HDR, json={"enabled": "false"})
        assert pat.status_code == 200 and pat.json()["enabled"] is False


def test_m7_r2_clients_no_store_headers_and_weak_token_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _ = _setup(tmp_path, monkeypatch)
    with TestClient(app) as client:
        g = client.get("/api/clients", headers=HDR)
        assert g.status_code == 200
        assert "no-store" in g.headers.get("cache-control", "")

        p = client.post("/api/clients", headers=HDR, json={"name": "NoStoreCli", "text_tool_template": "Main Chain"})
        assert p.status_code == 200
        assert "no-store" in p.headers.get("cache-control", "")
        cid = p.json()["id"]

        pa = client.patch(f"/api/clients/{cid}", headers=HDR, json={"enabled": True})
        assert pa.status_code == 200
        assert "no-store" in pa.headers.get("cache-control", "")

        bad_rot = client.post(f"/api/clients/{cid}/rotate-token", headers=HDR, json={"new_token": "short"})
        assert bad_rot.status_code == 400

        ok_rot = client.post(f"/api/clients/{cid}/rotate-token", headers=HDR, json={"new_token": "custom-tok-0123456789"})
        assert ok_rot.status_code == 200
        assert "no-store" in ok_rot.headers.get("cache-control", "")


def test_patch_client_unused_capabilities_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _ = _setup(tmp_path, monkeypatch)
    with TestClient(app) as client:
        c = client.post("/api/clients", headers=HDR, json={"name": "WaiverCli", "text_tool_template": "Main Chain"}).json()
        cid = c["id"]
        assert c["unused_capabilities"] == []
        patched = client.patch(f"/api/clients/{cid}", headers=HDR, json={"unused_capabilities": ["VISION", "VIDEO"]})
        assert patched.status_code == 200
        assert patched.json()["unused_capabilities"] == ["VISION", "VIDEO"]
        rows = {r["id"]: r for r in client.get("/api/clients", headers=HDR).json()["clients"]}
        assert rows[cid]["unused_capabilities"] == ["VISION", "VIDEO"]
        assert client.patch(f"/api/clients/{cid}", headers=HDR, json={"unused_capabilities": ["TEXT_TOOL"]}).status_code == 400
        assert client.patch(f"/api/clients/{cid}", headers=HDR, json={"unused_capabilities": "VISION"}).status_code == 400
        cleared = client.patch(f"/api/clients/{cid}", headers=HDR, json={"unused_capabilities": []})
        assert cleared.status_code == 200 and cleared.json()["unused_capabilities"] == []
