"""Unit tests for L4a_cli/cli_tray_platform (autostart, single instance lock, OS file opening)."""
from __future__ import annotations

from contextlib import suppress
import ctypes
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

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


def test_single_instance_guard_win32_64bit_handle_not_truncated(monkeypatch: pytest.MonkeyPatch) -> None:
    closed: list[int] = []
    high_handle = 0x1_8000_1234
    last_err = 0

    class _FakeFn:
        def __init__(self, impl: object) -> None:
            self.argtypes: tuple[object, ...] | None = None
            self.restype: object = None
            self._impl = impl

        def __call__(self, *args: object) -> object:
            assert self.argtypes is not None and self.restype is not None
            return self._impl(*args)  # type: ignore[operator]

    fake_k32 = SimpleNamespace(
        CreateMutexW=_FakeFn(lambda _sa, _own, _name: high_handle),
        CloseHandle=_FakeFn(lambda h: closed.append(int(h)) or True),
    )
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "WinDLL", lambda *_a, **_kw: fake_k32)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: last_err)

    g = SingleInstanceGuard("NHTest64BitHandle")
    assert g.acquire() is True
    assert fake_k32.CreateMutexW.argtypes == (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
    assert fake_k32.CreateMutexW.restype is ctypes.c_void_p
    assert fake_k32.CloseHandle.argtypes == (ctypes.c_void_p,)
    assert fake_k32.CloseHandle.restype is ctypes.c_bool
    assert g._handle == high_handle
    g.release()
    assert closed == [high_handle] and g._handle is None

    last_err = 183
    g_dup = SingleInstanceGuard("NHTest64BitHandle")
    assert g_dup.acquire() is False
    assert closed == [high_handle, high_handle]


def test_single_instance_guard_posix_flock_recovers_stale_lockfile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stale = tmp_path / "NHStaleTest.lock"
    stale.write_text("999999", encoding="utf-8")

    held_fds: dict[int, str] = {}
    real_close = os.close

    def _fake_flock(fd: int, op: int) -> None:
        assert op == (2 | 4)
        path_key = str(stale.resolve())
        if any(p == path_key and other_fd != fd for other_fd, p in held_fds.items()):
            raise BlockingIOError("already locked")
        held_fds[fd] = path_key

    def _fake_close(fd: int) -> None:
        held_fds.pop(fd, None)
        real_close(fd)

    fake_fcntl = SimpleNamespace(LOCK_EX=2, LOCK_NB=4, flock=_fake_flock)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setitem(sys.modules, "fcntl", fake_fcntl)
    monkeypatch.setattr(os, "close", _fake_close)

    g1 = SingleInstanceGuard("NHStaleTest", lock_dir=tmp_path)
    g2 = SingleInstanceGuard("NHStaleTest", lock_dir=tmp_path)
    assert g1.acquire() is True
    assert g2.acquire() is False
    g1.release()
    assert g2.acquire() is True
    g2.release()


def test_configure_tray_logging_repeated_calls_do_not_stack_excepthook(tmp_path: Path) -> None:
    import logging
    from app.atoms.L1_persistence.repo_logs_diagnostics import query_system_events
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L1_persistence.sqlite_tx import read_connection
    from app.atoms.L4a_cli.cli_tray_platform import configure_tray_logging

    db = tmp_path / "tray_stack.db"
    init_database(db)
    lgr_name = f"app.tray.stack.{tmp_path.name}"
    orig_hook = sys.excepthook
    try:
        configure_tray_logging(tmp_path, db_path=db, logger_name=lgr_name)
        log_p = configure_tray_logging(tmp_path, db_path=db, logger_name=lgr_name)
        assert getattr(sys.excepthook, "_nh_prev_hook", None) is orig_hook
        try:
            raise RuntimeError("repeated hook boom")
        except RuntimeError as exc:
            sys.excepthook(type(exc), exc, exc.__traceback__)
        with read_connection(db) as rconn:
            ev = query_system_events(rconn, event_code="NH_TRAY_CRASH")
            assert ev["total"] == 1
        assert log_p.read_text(encoding="utf-8").count("NH_TRAY_CRASH") == 1
    finally:
        sys.excepthook = orig_hook
        lgr = logging.getLogger(lgr_name)
        for h in list(lgr.handlers):
            lgr.removeHandler(h)
            with suppress(Exception):
                h.close()


def test_configure_tray_logging_early_crash_skips_missing_db_without_creating_empty_file(tmp_path: Path) -> None:
    import logging
    from app.atoms.L4a_cli.cli_tray_platform import configure_tray_logging

    missing_db = tmp_path / "uninitialized.db"
    lgr_name = f"app.tray.early.{tmp_path.name}"
    orig_hook = sys.excepthook
    try:
        log_p = configure_tray_logging(tmp_path, db_path=missing_db, logger_name=lgr_name)
        try:
            raise RuntimeError("early crash before db init")
        except RuntimeError as exc:
            sys.excepthook(type(exc), exc, exc.__traceback__)
        assert not missing_db.exists()
        assert "NH_TRAY_CRASH" in log_p.read_text(encoding="utf-8")
    finally:
        sys.excepthook = orig_hook
        lgr = logging.getLogger(lgr_name)
        for h in list(lgr.handlers):
            lgr.removeHandler(h)
            with suppress(Exception):
                h.close()
