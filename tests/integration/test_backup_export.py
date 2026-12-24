"""Integration checks for a WAL-backed backup export."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from app.atoms.L0_foundation.backup_archive import inspect_archive
from app.atoms.L1_persistence.backup_snapshot import export_backup
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
import app.atoms.L1_persistence.backup_snapshot.atom as snapshot_atom


def test_wal_snapshot_survives_concurrent_writer_and_does_not_checkpoint(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "wal.db"
    data = tmp_path / "data"
    data.mkdir()
    init_database(db)
    (data / "ui_users.json").write_text('{"version":1,"users":[],"client_owners":{}}', encoding="utf-8")
    (data / "tray_config.json").write_text(
        '{"host":"127.0.0.1","port":8000,"bridge_log_level":"WARNING",'
        '"allow_loopback_upstream":false,"auto_start":true,"tailnet_host":""}', encoding="utf-8"
    )
    with transaction(db) as conn:
        conn.execute(
            "INSERT INTO providers(id,name,prefix,base_url,protocol,auth_mode,billing_mode,created_at,updated_at) "
            "VALUES('before','Before','B','https://example.test','openai','api_key','topup',1,1)"
        )
    writer_done = threading.Event()
    original = snapshot_atom.read_transaction

    @contextmanager
    def snapshot_then_write(target):
        with original(target) as conn:
            conn.execute('SELECT * FROM "providers"').fetchall()
            def write():
                with transaction(db) as writer:
                    writer.execute(
                        "INSERT INTO providers(id,name,prefix,base_url,protocol,auth_mode,billing_mode,created_at,updated_at) "
                        "VALUES('during','During','D','https://example.test','openai','api_key','topup',2,2)"
                    )
                writer_done.set()
            thread = threading.Thread(target=write)
            thread.start()
            thread.join(timeout=5)
            assert writer_done.is_set()
            yield conn

    monkeypatch.setattr(snapshot_atom, "read_transaction", snapshot_then_write)
    archive = export_backup(db, data)
    payload = inspect_archive(archive).payloads["db/providers.json"]
    rows = json.loads(payload)
    assert [row["id"] for row in rows] == ["before"]
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT id FROM providers ORDER BY id").fetchall() == [("before",), ("during",)]
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"


def test_export_without_optional_sidecars_uses_defaults_without_creating_files(tmp_path: Path) -> None:
    db = tmp_path / "router.db"
    data = tmp_path / "data"
    data.mkdir()
    init_database(db)

    inspected = inspect_archive(export_backup(db, data))

    assert json.loads(inspected.payloads["sidecars/ui_users.json"]) == {
        "version": 1, "users": [], "client_owners": {}
    }
    assert not (data / "ui_users.json").exists()
    assert not (data / "tray_config.json").exists()
