from __future__ import annotations

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.backup_snapshot import export_backup
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.backup_coordination import RestoreCoordinator
from app.atoms.L4b_http.http_backup import router as download_router
from app.atoms.L4b_http.http_backup_preflight import router as preflight_router
from app.atoms.L4b_http.http_backup_apply import router as apply_router
from app.main import _SecurityHeadersMiddleware

ORIGIN = {"Origin": "http://127.0.0.1:8000", "Sec-Fetch-Site": "same-origin"}


def _target(tmp_path: Path, name: str) -> tuple[Path, Path]:
    data = tmp_path / name
    data.mkdir()
    db = tmp_path / f"{name}.db"
    init_database(db)
    (data / "ui_users.json").write_text('{"version":1,"users":[],"client_owners":{}}', encoding="utf-8")
    (data / "tray_config.json").write_text(
        '{"host":"127.0.0.1","port":8000,"bridge_log_level":"WARNING",'
        '"allow_loopback_upstream":false,"auto_start":true,"tailnet_host":""}', encoding="utf-8")
    with transaction(db) as conn:
        conn.execute("INSERT INTO templates(id,name,sort_order,created_at,updated_at) VALUES('tpl','Main',1,1,1)")
    return db, data


def test_http_preflight_apply_matches_core_and_preserves_destination_logs(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-http-backup-secret-key")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    source_db, source_data = _target(tmp_path, "source")
    archive = export_backup(source_db, source_data)
    target_db, target_data = _target(tmp_path, "target")
    with transaction(target_db) as conn:
        conn.execute("DELETE FROM templates")
        conn.execute("INSERT INTO system_events(ts_utc,severity,category,event_code,component,message_redacted) "
                     "VALUES('2026-01-01T00:00:00Z','INFO','test','keep-http-log','test','preserve')")
    app = FastAPI()
    app.add_middleware(_SecurityHeadersMiddleware)
    app.state.db_path = target_db
    app.state.data_dir = target_data
    app.state.backup_coordinator = RestoreCoordinator(target_db)
    app.state.backup_coordinator.acquire_process_lock()
    app.state.snapshot_cache = Mock()
    app.state.snapshot_cache.refresh_snapshot_from_db = Mock()
    app.state.sse_hub = Mock()
    app.include_router(download_router)
    app.include_router(preflight_router)
    app.include_router(apply_router)
    try:
        with TestClient(app) as api:
            preview = api.post("/api/backup/preflight", content=archive,
                               headers={**ORIGIN, "Content-Type": "application/zip"})
            assert preview.status_code == 200, preview.text
            assert preview.headers["cache-control"] == "no-store"
            data = preview.json()
            assert data["browser"] == "absent" and data["log_preserved"] is True
            assert data["diff"]["templates"]
            bad = api.post("/api/backup/apply", headers=ORIGIN, json={
                "preflight_token": data["preflight_token"], "archive_sha256": "0" * 64,
                "target_revision": data["target_revision"], "confirm_digest": "0" * 64,
            })
            assert bad.status_code == 409
            assert bad.headers["cache-control"] == "no-store"
            applied = api.post("/api/backup/apply", headers=ORIGIN, json={
                "preflight_token": data["preflight_token"], "archive_sha256": data["archive_sha256"],
                "target_revision": data["target_revision"], "confirm_digest": data["archive_sha256"],
            })
            assert applied.status_code == 200, applied.text
            assert applied.json()["persisted"] is True
            assert api.post("/api/backup/apply", headers=ORIGIN, json={
                "preflight_token": data["preflight_token"], "archive_sha256": data["archive_sha256"],
                "target_revision": data["target_revision"], "confirm_digest": data["archive_sha256"],
            }).status_code == 409
            with transaction(target_db) as conn:
                assert conn.execute("SELECT count(*) FROM templates WHERE id='tpl'").fetchone()[0] == 1
                assert conn.execute("SELECT message_redacted FROM system_events WHERE event_code='keep-http-log'").fetchone()[0] == "preserve"
            app.state.sse_hub.broadcast.assert_called_once()
    finally:
        app.state.backup_coordinator.release_process_lock()


def test_http_preflight_is_bound_to_principal_and_target_revision(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-http-backup-secret-key")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    source_db, source_data = _target(tmp_path, "source-binding")
    archive = export_backup(source_db, source_data)
    target_db, target_data = _target(tmp_path, "target-binding")
    app = FastAPI()
    app.add_middleware(_SecurityHeadersMiddleware)
    app.state.db_path = target_db
    app.state.data_dir = target_data
    app.state.backup_coordinator = RestoreCoordinator(target_db)
    app.state.backup_coordinator.acquire_process_lock()
    app.state.snapshot_cache = Mock()
    app.state.sse_hub = Mock()
    for router in (download_router, preflight_router, apply_router):
        app.include_router(router)
    try:
        with TestClient(app) as api:
            preview = api.post("/api/backup/preflight", content=archive,
                               headers={**ORIGIN, "Content-Type": "application/zip"})
            body = preview.json()
            store = app.state.backup_preflight_store
            original_actor = store.pending.actor
            store.pending.actor = "different-actor"
            wrong_actor = api.post("/api/backup/apply", headers=ORIGIN, json={
                "preflight_token": body["preflight_token"], "archive_sha256": body["archive_sha256"],
                "target_revision": body["target_revision"], "confirm_digest": body["archive_sha256"],
            })
            assert wrong_actor.status_code == 403
            store.pending.actor = original_actor
            with transaction(target_db) as conn:
                conn.execute("UPDATE templates SET name='Changed after preview' WHERE id='tpl'")
            stale = api.post("/api/backup/apply", headers=ORIGIN, json={
                "preflight_token": body["preflight_token"], "archive_sha256": body["archive_sha256"],
                "target_revision": body["target_revision"], "confirm_digest": body["archive_sha256"],
            })
            assert stale.status_code == 409
            assert stale.headers["cache-control"] == "no-store"
            assert "stale" in stale.json()["detail"]
    finally:
        app.state.backup_coordinator.release_process_lock()


def test_concurrent_apply_is_rejected_and_failed_upload_releases_admission(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-http-backup-secret-key")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    source_db, source_data = _target(tmp_path, "source-concurrent")
    archive = export_backup(source_db, source_data)
    target_db, target_data = _target(tmp_path, "target-concurrent")
    app = FastAPI()
    app.add_middleware(_SecurityHeadersMiddleware)
    app.state.db_path = target_db
    app.state.data_dir = target_data
    app.state.backup_coordinator = RestoreCoordinator(target_db)
    app.state.backup_coordinator.acquire_process_lock()
    app.state.snapshot_cache = Mock()
    app.state.sse_hub = Mock()
    for router in (download_router, preflight_router, apply_router):
        app.include_router(router)
    entered, release = Event(), Event()

    def slow_apply(*args, **kwargs):
        entered.set()
        assert release.wait(timeout=10)
        return SimpleNamespace(operation_id="op", archive_sha256="bound", persisted=False,
                               runtime_synced=False, recovery_required=False, log_preserved=True,
                               browser_pending=False, browser_failed=False)

    monkeypatch.setattr("app.atoms.L4b_http.http_backup_apply.atom.apply_restore", slow_apply)
    try:
        with TestClient(app) as api:
            rejected = api.post("/api/backup/preflight", content=b"bad-zip", headers=ORIGIN)
            assert rejected.status_code == 400
            assert app.state.backup_preflight_store.uploading is False
            preview = api.post("/api/backup/preflight", content=archive,
                               headers={**ORIGIN, "Content-Type": "application/zip"})
            body = preview.json()
            apply_body = {"preflight_token": body["preflight_token"], "archive_sha256": body["archive_sha256"],
                          "target_revision": body["target_revision"], "confirm_digest": body["archive_sha256"]}
            with ThreadPoolExecutor(max_workers=1) as workers:
                first = workers.submit(api.post, "/api/backup/apply", headers=ORIGIN, json=apply_body)
                assert entered.wait(timeout=10)
                contender = api.post("/api/backup/apply", headers=ORIGIN, json=apply_body)
                assert contender.status_code == 409
                release.set()
                assert first.result(timeout=10).status_code == 200
    finally:
        release.set()
        app.state.backup_coordinator.release_process_lock()
