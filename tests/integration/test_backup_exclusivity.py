from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from pathlib import Path

import pytest
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.backup_journal import write_journal
from app.atoms.L1_persistence.backup_snapshot import export_backup
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L0_foundation.crypto_aead import generate_aead_key
from app.atoms.L2_domain.backup_coordination import RestoreCoordinator
from app.main import _BackupAdmissionMiddleware, _assert_backup_recovery_ready, create_app


def _journal(state: str) -> dict[str, object]:
    return {"version": 1, "operation_id": "op-crash", "archive_sha256": "sha256:a",
            "target_revision": "sha256:b", "principal_id": "local", "updated_at": 1.0,
            "state": state}


def test_startup_recovers_pending_journal_and_rejects_corrupt_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", generate_aead_key())
    path = tmp_path / "backup_restore_journal.json"
    data = tmp_path / "data"
    data.mkdir()
    db = tmp_path / "router.db"
    init_database(db)
    (data / "ui_users.json").write_text('{"version":1,"users":[],"client_owners":{}}', encoding="utf-8")
    (data / "tray_config.json").write_text(
        '{"host":"127.0.0.1","port":8000,"bridge_log_level":"WARNING",'
        '"allow_loopback_upstream":false,"auto_start":true,"tailnet_host":""}', encoding="utf-8")
    recovery = data / "backup-recovery-op-crash.zip"
    recovery.write_bytes(export_backup(db, data))
    sentinel = data / "request_logs_sentinel.txt"
    sentinel.write_text("destination log", encoding="utf-8")
    for state in ("prepared", "applying", "recovery_required"):
        write_journal(path, {**_journal(state), "recovery_archive": recovery.name})
        assert _assert_backup_recovery_ready(path, db, data) is None
        assert json.loads(path.read_text(encoding="utf-8"))["state"] == "committed"
        assert sentinel.read_text(encoding="utf-8") == "destination log"
        recovery.write_bytes(export_backup(db, data))
    write_journal(path, _journal("committed"))
    _assert_backup_recovery_ready(path, db, data)
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(RuntimeError, match="journal is invalid"):
        _assert_backup_recovery_ready(path, db, data)


def test_app_startup_never_enters_serving_state_with_pending_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    data_dir = tmp_path / "data"
    journal_path = data_dir / "backup_restore_journal.json"
    write_journal(journal_path, _journal("applying"))
    settings = SimpleNamespace(
        session_continuity_json="{}", db_path=tmp_path / "router.db", data_dir=data_dir,
        app_name="NH Router", version="0.9.27", ui_dist_dir=tmp_path / "ui-missing",
        daemon_state_path=data_dir / "daemon.json",
    )
    monkeypatch.setattr("app.main.get_settings", lambda: settings)
    app = create_app(db_path=settings.db_path, ui_dist_dir=settings.ui_dist_dir)
    with pytest.raises(Exception, match="recovery_required"):
        with TestClient(app):
            pytest.fail("application entered serving lifespan before recovery")
    coordinator = RestoreCoordinator(settings.db_path)
    coordinator.acquire_process_lock()
    coordinator.release_process_lock()


def test_admission_middleware_serves_no_request_during_recovery_quiesce(tmp_path: Path) -> None:
    coordinator = RestoreCoordinator(tmp_path / "router.db")
    coordinator.acquire_process_lock()
    coordinator.quiesce()
    seen: list[str] = []

    async def app(scope, receive, send) -> None:
        seen.append("served")
        await JSONResponse({"ok": True})(scope, receive, send)

    middleware = _BackupAdmissionMiddleware(app)
    messages = []
    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    scope = {"type": "http", "method": "GET", "path": "/health",
             "app": type("App", (), {"state": type("State", (), {"backup_coordinator": coordinator})()})()}
    asyncio.run(middleware(scope, receive, send))
    assert not seen
    assert messages[0]["status"] == 409
    coordinator.resume()
    asyncio.run(middleware(scope, receive, send))
    assert seen == ["served"]
    coordinator.release_process_lock()
