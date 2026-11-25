"""[ATOM] L4a_cli/cli_tray_platform — OS autostart registry, single-instance lock, clipboard, path open, settings UI
Layer: L4a_cli
CLI: none | Tool: none
Tx: none | Inputs: TrayConfig, Path, str -> Outputs: bool | TrayConfig | None
"""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
import traceback
from contextlib import suppress
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L1_persistence.sqlite_log_writer import write_system_event_sync
from app.atoms.L1_persistence.sqlite_tx import DbPath
from app.atoms.L4a_cli.cli_tray_daemon import TrayConfig
from app.config import get_settings

AUTOSTART_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_VALUE_NAME = "NHRouterTray"


def resolve_gui_python(python_exe: str | None = None) -> str:
    base = Path(python_exe or sys.executable)
    if sys.platform == "win32" and base.name.lower() == "python.exe":
        pyw = base.with_name("pythonw.exe")
        if pyw.is_file():
            return str(pyw)
    return str(base)


def build_autostart_command(python_exe: str | None = None) -> str:
    return f'"{resolve_gui_python(python_exe)}" -m app.cli.tray'


def _winreg_op(mode: str, name: str, value: str = "") -> str | None:
    import winreg

    acc = winreg.KEY_READ if mode == "get" else winreg.KEY_SET_VALUE
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, AUTOSTART_RUN_KEY, 0, acc) as key:
            if mode == "get":
                return str(winreg.QueryValueEx(key, name)[0])
            if mode == "set":
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
            else:
                winreg.DeleteValue(key, name)
    except OSError:
        return None
    return None


def is_autostart_enabled(*, reg_backend: Any = None) -> bool:
    if reg_backend is not None:
        return bool(reg_backend.get(AUTOSTART_VALUE_NAME))
    return False if sys.platform != "win32" else bool(_winreg_op("get", AUTOSTART_VALUE_NAME))


def set_autostart(enabled: bool, *, python_exe: str | None = None, reg_backend: Any = None) -> bool:
    if reg_backend is None and sys.platform != "win32":
        return False
    cmd = build_autostart_command(python_exe) if enabled else ""
    if reg_backend is not None:
        reg_backend.set(AUTOSTART_VALUE_NAME, cmd) if enabled else reg_backend.delete(AUTOSTART_VALUE_NAME)
    else:
        _winreg_op("set" if enabled else "delete", AUTOSTART_VALUE_NAME, cmd)
    return True


def _win_k32() -> Any:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes, k32.CreateMutexW.restype = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p), ctypes.c_void_p
    k32.CloseHandle.argtypes, k32.CloseHandle.restype = (ctypes.c_void_p,), ctypes.c_bool
    return k32


class SingleInstanceGuard:
    """Prevent duplicate NH Router tray instances on the same host."""
    def __init__(self, mutex_name: str = "NHRouterTraySingleInstance", *, lock_dir: Path | None = None) -> None:
        self.mutex_name, self.lock_dir = mutex_name, lock_dir
        self._handle: int | None = None
        self._fd: int | None = None

    def acquire(self) -> bool:
        if sys.platform == "win32":
            k32 = _win_k32()
            handle = k32.CreateMutexW(None, False, self.mutex_name)
            if not handle or ctypes.get_last_error() == 183:
                if handle:
                    k32.CloseHandle(handle)
                return False
            self._handle = int(handle)
            return True
        import fcntl
        lock_base = self.lock_dir or get_settings().data_dir
        lock_base.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(lock_base / f"{self.mutex_name}.lock"), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        return True

    def release(self) -> None:
        if self._handle is not None and sys.platform == "win32":
            _win_k32().CloseHandle(self._handle)
            self._handle = None
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None
            lock_base = self.lock_dir or get_settings().data_dir
            (lock_base / f"{self.mutex_name}.lock").unlink(missing_ok=True)


def copy_to_clipboard(text: str) -> bool:
    if sys.platform == "win32":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(["clip"], input=text, text=True, check=False, creationflags=flags)
        if res.returncode == 0:
            return True
    try:
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        root.destroy()
        return True
    except Exception:
        return False


def open_path_in_os(target: Path) -> bool:
    p = Path(target)
    if not p.exists():
        return False
    if sys.platform == "win32":
        os.startfile(str(p))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p)])
    return True


def open_settings_dialog(cfg: TrayConfig, *, icon_path: Path | None = None) -> TrayConfig | None:
    import tkinter as tk
    from tkinter import messagebox, ttk

    result: list[TrayConfig] = []
    ver = get_settings().version
    root = tk.Tk()
    root.title(f"Cấu hình NH Router v{ver}")
    root.resizable(False, False)
    if icon_path is not None and icon_path.is_file() and sys.platform == "win32":
        with suppress(Exception):
            root.iconbitmap(default=str(icon_path))
    frm = ttk.Frame(root, padding=14)
    frm.grid(sticky="nsew")
    v_host = tk.StringVar(value=cfg.host)
    v_port = tk.StringVar(value=str(cfg.port))
    v_lvl = tk.StringVar(value=cfg.bridge_log_level)
    v_loop = tk.BooleanVar(value=cfg.allow_loopback_upstream)
    v_auto = tk.BooleanVar(value=cfg.auto_start)
    rows = (
        ("Host:", ttk.Entry(frm, textvariable=v_host, width=26)),
        ("Port:", ttk.Entry(frm, textvariable=v_port, width=26)),
        ("Bridge Log:", ttk.Combobox(frm, textvariable=v_lvl, values=("WARNING", "INFO", "DEBUG"), state="readonly", width=23)),
    )
    for idx, (lbl, widget) in enumerate(rows):
        ttk.Label(frm, text=lbl).grid(row=idx, column=0, sticky="w", pady=4)
        widget.grid(row=idx, column=1, sticky="ew", pady=4, padx=(8, 0))
    checks = (("Cho phép Upstream cục bộ (loopback)", v_loop), ("Tự chạy Server khi mở Khay hệ thống", v_auto))
    for r_i, (txt, var) in enumerate(checks, 3):
        ttk.Checkbutton(frm, text=txt, variable=var).grid(row=r_i, column=0, columnspan=2, sticky="w", pady=4)

    def _on_save() -> None:
        try:
            parsed = TrayConfig(v_host.get().strip(), int(v_port.get().strip()), v_lvl.get().strip(),
                                v_loop.get(), v_auto.get(), tailnet_host=cfg.tailnet_host)
            result.append(parsed)
            root.destroy()
        except ValueError as exc:
            messagebox.showerror("Cấu hình không hợp lệ", str(exc), parent=root)

    btns = ttk.Frame(frm)
    btns.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(10, 0))
    ttk.Label(btns, text=f"Phiên bản v{ver}").pack(side="left", padx=(0, 12))
    ttk.Button(btns, text="Hủy", command=root.destroy).pack(side="right", padx=(6, 0))
    ttk.Button(btns, text="Lưu & Áp dụng", command=_on_save).pack(side="right")
    root.mainloop()
    return result[0] if result else None


class _NhTrayFileHandler(RotatingFileHandler):
    pass


class _NhTrayExcepthook:
    def __init__(self, lgr: logging.Logger, db_path: DbPath | None, prev_hook: Any) -> None:
        self.lgr, self.db_path, self._nh_prev_hook = lgr, db_path, prev_hook

    def __call__(self, exc_type: type[BaseException], exc_val: BaseException, exc_tb: Any) -> None:
        clean = redact_secrets("".join(traceback.format_exception(exc_type, exc_val, exc_tb)))[:1024]
        self.lgr.error("NH_TRAY_CRASH %s", clean)
        if self.db_path is not None and Path(self.db_path).is_file():
            ev = {"severity": "ERROR", "category": "lifecycle", "event_code": "NH_TRAY_CRASH",
                  "component": "tray", "message_redacted": clean}
            write_system_event_sync(self.db_path, ev)
        self._nh_prev_hook(exc_type, exc_val, exc_tb)


def configure_tray_logging(
    data_dir: Path | str, *, db_path: DbPath | None = None, logger_name: str = "app.tray",
) -> Path:
    log_dir = Path(data_dir) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "nh-router-tray.log"
    lgr = logging.getLogger(logger_name)
    for old_h in list(lgr.handlers):
        if isinstance(old_h, _NhTrayFileHandler):
            lgr.removeHandler(old_h)
            with suppress(Exception):
                old_h.close()
    s = get_settings()
    fh = _NhTrayFileHandler(log_path, maxBytes=s.log_file_max_bytes, backupCount=s.log_file_backups, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    lgr.addHandler(fh)
    lgr.setLevel(logging.INFO)
    prev_hook = getattr(sys.excepthook, "_nh_prev_hook", sys.excepthook)
    sys.excepthook = _NhTrayExcepthook(lgr, db_path, prev_hook)
    return log_path
