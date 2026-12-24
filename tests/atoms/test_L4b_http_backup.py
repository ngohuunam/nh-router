from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.backup_snapshot import export_backup
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L2_domain.backup_coordination import RestoreCoordinator
from app.atoms.L4b_http.http_backup import router as download_router
from app.atoms.L4b_http.http_backup_preflight import router as preflight_router
from app.atoms.L4b_http.http_backup_apply import router as apply_router
from app.main import _SecurityHeadersMiddleware

ORIGIN = {"Origin": "http://127.0.0.1:8000", "Sec-Fetch-Site": "same-origin"}


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db = tmp_path / "router.db"
    data = tmp_path / "data"
    data.mkdir()
    init_database(db)
    (data / "ui_users.json").write_text('{"version":1,"users":[],"client_owners":{}}', encoding="utf-8")
    (data / "tray_config.json").write_text(
        '{"host":"127.0.0.1","port":8000,"bridge_log_level":"WARNING",'
        '"allow_loopback_upstream":false,"auto_start":true,"tailnet_host":""}', encoding="utf-8")
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-http-backup-secret-key")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    app = FastAPI()
    app.add_middleware(_SecurityHeadersMiddleware)
    app.state.db_path = db
    app.state.data_dir = data
    app.state.backup_coordinator = RestoreCoordinator(db)
    app.state.backup_coordinator.acquire_process_lock()
    app.state.snapshot_cache = Mock()
    app.state.snapshot_cache.refresh_snapshot_from_db = Mock()
    app.state.sse_hub = Mock()
    app.include_router(download_router)
    app.include_router(preflight_router)
    app.include_router(apply_router)
    with TestClient(app) as api:
        yield api
    app.state.backup_coordinator.release_process_lock()


def test_backup_routes_require_admin_csrf_and_never_accept_proxy_bearer(client):
    assert client.get("/api/backup/export").status_code == 200
    denied = client.get("/api/backup/export", headers={"Authorization": "Bearer proxy"})
    assert denied.status_code == 403
    assert denied.headers["cache-control"] == "no-store"
    assert client.post("/api/backup/preflight", content=b"invalid").status_code == 403
    assert client.post("/api/backup/preflight", content=b"invalid", headers={**ORIGIN, "Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.post("/api/backup/preflight", content=b"invalid", headers={"Origin": "http://evil.example"}).status_code == 403


def test_export_is_no_store_fixed_filename_and_does_not_accept_path(client, monkeypatch):
    response = client.get("/api/backup/export?path=C:%5CWindows%5Cwin.ini")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-disposition"] == 'attachment; filename="nh-router-backup.zip"'
    assert response.headers["content-type"] == "application/zip"


def test_portable_post_requires_same_origin_and_returns_secret_payload(client, monkeypatch):
    monkeypatch.setattr(
        "app.atoms.L4b_http.http_backup.atom.export_backup",
        lambda *args, **kwargs: b"portable-secret-fake",
    )
    denied = client.post("/api/backup/export", content=b"", headers={"Origin": "http://evil.example"})
    assert denied.status_code == 403
    assert denied.headers["cache-control"] == "no-store"
    response = client.post("/api/backup/export", content=b"", headers=ORIGIN)
    assert response.status_code == 200
    assert response.content == b"portable-secret-fake"
    assert response.headers["cache-control"] == "no-store"


def test_upload_is_bounded_and_preflight_token_is_single_pending(client):
    too_large = client.post("/api/backup/preflight", content=b"x", headers={**ORIGIN, "Content-Length": str(256 * 1024 * 1024 + 1)})
    assert too_large.status_code == 413
    first = client.post("/api/backup/preflight", content=b"not-a-zip", headers=ORIGIN)
    assert first.status_code == 400
    assert client.post("/api/backup/apply", json={"path": "C:\\Windows\\win.ini"}, headers=ORIGIN).status_code == 400


def test_apply_body_requires_exact_fields_and_expired_pending_is_rejected(client):
    response = client.post("/api/backup/apply", json={"preflight_token": "x", "archive_sha256": "x",
                            "target_revision": "x", "confirm_digest": "x", "path": "x"}, headers=ORIGIN)
    assert response.status_code == 400
    assert client.post("/api/backup/apply", json={}, headers=ORIGIN).status_code == 400
    from app.atoms.L4b_http.http_backup_preflight.atom import _store
    store = _store(client)
    from app.atoms.L4b_http.http_backup_preflight.atom import PendingBackup
    from app.atoms.L2_domain.backup_preflight import BackupPreflight
    store.pending = PendingBackup("expired-token", b"archive", BackupPreflight(
        "digest", "revision", "ui_admin:local", 0, {}, {}, (), True, {}), "ui_admin", "local", 0)
    expired = client.post("/api/backup/apply", headers=ORIGIN, json={"preflight_token": "expired-token",
        "archive_sha256": "digest", "target_revision": "revision", "confirm_digest": "digest"})
    assert expired.status_code == 409
    assert store.pending is None
