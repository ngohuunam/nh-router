"""Unit tests for L4a_cli/cli_tray_platform (autostart, single instance lock, OS file opening)."""
from __future__ import annotations

import sys
from pathlib import Path

from app.atoms.L4a_cli.cli_tray_platform import (
    SingleInstanceGuard,
    build_autostart_command,
    is_autostart_enabled,
    open_path_in_os,
    set_autostart,
)


class _FakeRegBackend:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get(self, name: str) -> str | None:
        return self.values.get(name)

    def set(self, name: str, value: str) -> None:
        self.values[name] = value

    def delete(self, name: str) -> None:
        self.values.pop(name, None)


def test_autostart_command_and_registry_backend() -> None:
    cmd = build_autostart_command(sys.executable)
    assert "-m app.cli.tray" in cmd

    reg = _FakeRegBackend()
    assert is_autostart_enabled(reg_backend=reg) is False
    assert set_autostart(True, python_exe=sys.executable, reg_backend=reg) is True
    assert is_autostart_enabled(reg_backend=reg) is True
    assert "-m app.cli.tray" in (reg.get("NHRouterTray") or "")
    assert set_autostart(False, reg_backend=reg) is True
    assert is_autostart_enabled(reg_backend=reg) is False


def test_single_instance_guard_acquire_and_release(tmp_path: Path) -> None:
    name = f"NHRouterTestLock_{tmp_path.name}"
    g1 = SingleInstanceGuard(name, lock_dir=tmp_path)
    g2 = SingleInstanceGuard(name, lock_dir=tmp_path)
    assert g1.acquire() is True
    assert g2.acquire() is False
    g1.release()
    assert g2.acquire() is True
    g2.release()


def test_open_path_in_os_rejects_missing_file(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.log"
    assert open_path_in_os(missing) is False


def test_configure_tray_logging_and_crash_event(tmp_path: Path) -> None:
    import logging
    from contextlib import suppress
    from app.atoms.L1_persistence.repo_logs_diagnostics import query_system_events
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L1_persistence.sqlite_tx import read_connection
    from app.atoms.L4a_cli.cli_tray_platform import configure_tray_logging

    db = tmp_path / "tray.db"
    init_database(db)
    lgr_name = f"app.tray.test.{tmp_path.name}"
    orig_hook = sys.excepthook
    try:
        log_p = configure_tray_logging(tmp_path, db_path=db, logger_name=lgr_name)
        assert log_p.name == "nh-router-tray.log"
        try:
            raise RuntimeError("tray boom Bearer sk-tray-secret-123456")
        except RuntimeError as exc:
            sys.excepthook(type(exc), exc, exc.__traceback__)
        with read_connection(db) as rconn:
            ev = query_system_events(rconn, event_code="NH_TRAY_CRASH")
            assert ev["total"] == 1
            assert "sk-tray-secret-123456" not in ev["items"][0]["message_redacted"]
    finally:
        sys.excepthook = orig_hook
        lgr = logging.getLogger(lgr_name)
        for h in list(lgr.handlers):
            lgr.removeHandler(h)
            with suppress(Exception):
                h.close()
