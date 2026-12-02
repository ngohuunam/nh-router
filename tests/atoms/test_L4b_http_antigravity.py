"""Unit tests for L4b_http/http_antigravity."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.main import create_app


def test_http_antigravity_status_sync_and_unsync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = tmp_path / "http_ag.db"
    data_dir = tmp_path / "data"
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("NH_ROUTER_DB", str(db))
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(data_dir))
    monkeypatch.setenv("NH_ROUTER_PORT", "8234")
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-http-ag-secret")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    init_database(db)
    with transaction(db) as tx:
        create_provider(
            tx,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup", "extra": {"auth_optional": True},
            },
        )
        create_leg(
            tx,
            {
                "id": "L1", "provider_id": "p1", "name": "Claude", "model_id": "claude-4",
                "antigravity_config": {"enabled": True, "alias": "claude-4"},
            },
        )

    hdr = {"Origin": "http://127.0.0.1:8234"}
    ide_p = tmp_path / "ide_settings.json"
    cli_p = tmp_path / "cli_settings.json"
    app = create_app(db_path=db, ui_dist_dir=tmp_path / "missing_ui")
    with TestClient(app) as tc:
        # CSRF protection rejects mutation without Origin
        assert tc.post("/api/antigravity/sync", json={}).status_code == 403

        r_sync = tc.post(
            "/api/antigravity/sync",
            headers=hdr,
            json={"client_id": "cli-antigravity-byom", "unlock_orchestrator": True, "model_prefix": "[BYOM]", "ide_settings_path": str(ide_p), "cli_settings_path": str(cli_p)},
        )
        assert r_sync.status_code == 200
        body = r_sync.json()
        assert body["settings_changed"] is True
        assert body["settings"]["unlock_orchestrator"] is True
        assert body["client_id"] == "cli-antigravity-byom"
        assert "sk-client-" not in r_sync.text

        # Second call is idempotent
        r_sync2 = tc.post("/api/antigravity/sync", headers=hdr, json={"client_id": "cli-antigravity-byom"})
        assert r_sync2.status_code == 200
        assert r_sync2.json()["settings_changed"] is False
        with transaction(db) as tx:
            assert tx.execute("SELECT COUNT(*) FROM clients WHERE id = 'cli-antigravity-byom'").fetchone()[0] == 1
        missing = tc.post("/api/antigravity/sync", headers=hdr, json={"client_id": "missing-custom"})
        assert missing.status_code == 404
        assert "Client not found" in missing.text

        r_st = tc.get("/api/antigravity/status")
        assert r_st.status_code == 200
        assert r_st.json()["exported_count"] == 1
        assert r_st.json()["surfaces"]["ide"]["synced"] is True

        r_un = tc.post("/api/antigravity/unsync", headers=hdr)
        assert r_un.status_code == 200
        assert r_un.json()["settings_changed"] is True
        assert "jetski.cloudCodeUrl" not in json.loads(ide_p.read_text(encoding="utf-8"))
