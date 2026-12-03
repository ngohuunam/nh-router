"""[ATOM] L4a_cli/cli_tray_app — System tray menu, actions, lifecycle controller, and nhctl tray command
Layer: L4a_cli
CLI: nhctl tray | Tool: none
Tx: none | Inputs: Namespace, TrayConfig -> Outputs: CliResult | int
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L4a_cli.cli_flying_app import FlyingLogProcess
from app.atoms.L4a_cli.cli_flying_native import NativeLaunchError
from app.atoms.L4a_cli.cli_runtime_core import EXIT_CONFLICT, CliCommandError, CliResult
from app.atoms.L4a_cli.cli_tray_daemon import (
    STATUS_TEXT, ManagedRouterProcess, TrayConfig,
    format_tray_status_title, format_tray_version_line, load_tray_config, save_tray_config,
)
from app.atoms.L4a_cli.cli_tray_icon import export_logo_assets, render_tray_icon
from app.atoms.L4a_cli.cli_tray_platform import (
    SingleInstanceGuard, copy_to_clipboard, is_autostart_enabled,
    open_path_in_os, open_settings_dialog, set_autostart,
)
from app.config import ROOT_DIR, get_settings

class TrayAppController:
    """Coordinate NH Router system tray icon, menu actions, and status polling."""
    def __init__(
        self, *, cfg: TrayConfig, data_dir: Path, process: ManagedRouterProcess,
        browser_opener: Callable[[str], bool] = webbrowser.open, clipboard_fn: Callable[[str], bool] = copy_to_clipboard,
        path_opener: Callable[[Path], bool] = open_path_in_os,
        settings_dialog_fn: Callable[..., TrayConfig | None] = open_settings_dialog,
        reg_backend: Any = None, show_autostart: bool | None = None,
    ) -> None:
        self.cfg, self.data_dir, self._proc = cfg, Path(data_dir), process
        self._browser, self._clip, self._open_path = browser_opener, clipboard_fn, path_opener
        self._dialog, self._reg = settings_dialog_fn, reg_backend
        self._show_autostart = (sys.platform == "win32") if show_autostart is None else show_autostart
        self._icon: Any = None
        self._stop_evt, self._settings_lock = threading.Event(), threading.Lock()
        self._snap: dict[str, Any] = process.status_snapshot()
        self._ico_path = ROOT_DIR / "assets" / "logo" / "nh-router-icon.ico"
        self._flying = FlyingLogProcess(lambda: self._proc.ui_url)
    def attach_icon(self, icon: Any) -> None:
        self._icon = icon
    def _notify(self, msg: str, title: str = "") -> None:
        if self._icon is not None and hasattr(self._icon, "notify"):
            try:
                self._icon.notify(msg, title or f"NH Router v{get_settings().version}")
            except Exception:
                return
    def status_title(self) -> str:
        return format_tray_status_title(self._snap, self.cfg.port, get_settings().version)
    def version_label(self) -> str:
        return format_tray_version_line(self._snap, get_settings().version)
    def build_menu(self, pystray_mod: Any) -> Any:
        item = pystray_mod.MenuItem
        sep = getattr(getattr(pystray_mod, "Menu", None), "SEPARATOR", None) or getattr(item, "SEPARATOR", "---")
        on_cfg = lambda _i, _m: threading.Thread(target=self.on_settings, daemon=True).start()
        items: list[Any] = [
            item(lambda _i: self.status_title(), None, enabled=False),
            item(lambda _i: self.version_label(), None, enabled=False),
            item("Mở Web UI", lambda _i, _m: self.on_open_ui(), default=True),
            item("Mở cửa sổ Log nổi", lambda _i, _m: self.on_flying_logs()),
            sep,
            item("Khởi động Server", lambda _i, _m: self.on_start(), enabled=lambda _i: self._snap["state"] in {"stopped", "error"}),
            item("Dừng Server", lambda _i, _m: self.on_stop(), enabled=lambda _i: bool(self._snap.get("managed"))),
            item("Khởi động lại Server", lambda _i, _m: self.on_restart()),
            item("Tải lại Snapshot (Reload)", lambda _i, _m: self.on_reload(),
                 enabled=lambda _i: self._snap["state"] in {"running", "running_external"}),
            sep,
            item("Sao chép URL Proxy (/v1)", lambda _i, _m: self.on_copy_proxy_url()),
            item("Kiểm tra sức khỏe (Doctor)", lambda _i, _m: self.on_doctor()),
            item("Cấu hình (Host / Port / Log)...", on_cfg),
            sep,
            item("Mở thư mục dữ liệu (data/)", lambda _i, _m: self.on_open_data_dir()),
            item("Xem file Log Server", lambda _i, _m: self.on_open_log()),
        ]
        if self._show_autostart:
            items.append(item("Tự khởi động cùng Windows", lambda _i, _m: self.on_toggle_autostart(),
                              checked=lambda _i: is_autostart_enabled(reg_backend=self._reg)))
        items.extend([sep, item("Thoát NH Router", lambda _i, _m: self.on_quit())])
        return pystray_mod.Menu(*items)
    def on_flying_logs(self) -> None:
        try:
            self._flying.show()
        except NativeLaunchError as exc:
            self._notify(str(exc))
    def on_open_ui(self) -> None:
        self._browser(self._proc.ui_url)
    def on_start(self) -> None:
        _ok, st = self._proc.start()
        self.poll_once()
        self._notify(f"Server đang {STATUS_TEXT.get(st, st).lower()} tại {self._proc.ui_url}")

    def on_stop(self) -> None:
        self._proc.stop()
        self.poll_once()
        self._notify("Đã dừng NH Router Server")

    def on_restart(self) -> None:
        self._proc.restart()
        self.poll_once()
        self._notify(f"Đang khởi động lại Server tại {self._proc.ui_url}")

    def on_reload(self) -> None:
        ok, msg = self._proc.reload_snapshot()
        self._notify(msg if ok else f"Reload thất bại: {msg}")

    def on_copy_proxy_url(self) -> None:
        ok = self._clip(self._proc.proxy_url)
        self._notify(f"Đã sao chép {self._proc.proxy_url}" if ok else f"URL Proxy: {self._proc.proxy_url}")

    def on_doctor(self) -> None:
        h, tv = self._proc.probe_health(), get_settings().version
        if not h:
            self._notify(f"Server đang ngoại tuyến (Tray v{tv}) tại {self._proc.ui_url}")
            return
        sv, rv = str(h.get("version") or tv), h.get("routing_version", "?")
        ver_txt = f"v{sv}" if sv == tv else f"Server v{sv} ≠ Tray v{tv}"
        self._notify(f"Online · {ver_txt} · routing r{rv} · {self._proc.ui_url}")

    def on_settings(self) -> None:
        if not self._settings_lock.acquire(blocking=False):
            return
        try:
            ico = self._ico_path if self._ico_path.is_file() else None
            new_cfg = self._dialog(self.cfg, icon_path=ico)
            if new_cfg is None or new_cfg == self.cfg:
                return
            was_managed = bool(self._snap.get("managed"))
            self.cfg = new_cfg
            save_tray_config(self.data_dir, new_cfg)
            self._proc.cfg = new_cfg
            if was_managed:
                self._proc.restart()
            self.poll_once()
            self._notify(f"Đã lưu cấu hình ({new_cfg.host}:{new_cfg.port})")
        finally:
            self._settings_lock.release()

    def on_open_data_dir(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._open_path(self.data_dir)

    def on_open_log(self) -> None:
        self._proc.log_file.parent.mkdir(parents=True, exist_ok=True)
        if not self._proc.log_file.exists():
            self._proc.log_file.write_text("", encoding="utf-8")
        self._open_path(self._proc.log_file)

    def on_toggle_autostart(self) -> None:
        nxt = not is_autostart_enabled(reg_backend=self._reg)
        set_autostart(nxt, reg_backend=self._reg)
        self._notify("Đã bật tự khởi động cùng Windows" if nxt else "Đã tắt tự khởi động cùng Windows")

    def on_quit(self) -> None:
        self._flying.close()
        self._stop_evt.set()
        self._proc.stop()
        if self._icon is not None:
            self._icon.stop()

    def poll_once(self) -> dict[str, Any]:
        prev = (self._snap.get("state"), self.status_title(), self.version_label())
        self._snap = self._proc.status_snapshot()
        if self._icon is not None:
            title = self.status_title()
            self._icon.title = title
            if self._snap["state"] != prev[0]:
                self._icon.icon = render_tray_icon(self._snap["state"], size=64)
            if (self._snap["state"], title, self.version_label()) != prev:
                self._icon.update_menu()
        return self._snap

    def _wait_ready_before_browser(self, max_wait_s: float = 4.0) -> None:
        deadline = time.monotonic() + max_wait_s
        while not self._stop_evt.is_set() and time.monotonic() < deadline:
            if self.poll_once()["state"] in {"running", "running_external", "error"}:
                break
            time.sleep(0.2)
        self.on_open_ui()

    def run(self, *, open_browser: bool = False) -> int:
        import pystray

        guard = SingleInstanceGuard()
        if not guard.acquire():
            return 1
        try:
            if not self._ico_path.is_file():
                export_logo_assets(self._ico_path.parent)
            if self.cfg.auto_start:
                self._proc.start()
            self._snap = self._proc.status_snapshot()
            img = render_tray_icon(self._snap["state"], size=64)
            icon = pystray.Icon("nh-router", img, self.status_title(), self.build_menu(pystray))
            self.attach_icon(icon)

            def _setup(ic: Any) -> None:
                ic.visible = True
                if open_browser:
                    self._wait_ready_before_browser()
                while not self._stop_evt.wait(2.5):
                    self.poll_once()

            icon.run(setup=_setup)
            return 0
        finally:
            self._flying.close()
            self._stop_evt.set()
            self._proc.stop()
            guard.release()


def run_tray(host: str | None = None, port: int | None = None, *, auto_start: bool | None = None, open_browser: bool = False) -> int:
    s = get_settings()
    b = load_tray_config(s.data_dir)
    cfg = TrayConfig(
        host=host or b.host, port=int(port if port is not None else b.port),
        bridge_log_level=b.bridge_log_level, allow_loopback_upstream=b.allow_loopback_upstream,
        auto_start=b.auto_start if auto_start is None else auto_start, tailnet_host=b.tailnet_host,
    )
    return TrayAppController(cfg=cfg, data_dir=s.data_dir, process=ManagedRouterProcess(cfg, s.data_dir)).run(open_browser=open_browser)


def _cmd_tray(ns: argparse.Namespace, _ctx: InvocationContext) -> CliResult:
    if ns.export_logo_dir:
        out = export_logo_assets(Path(ns.export_logo_dir))
        return CliResult(data={"exported": {k: str(v) for k, v in out.items()}}, text=f"Exported logo assets to {ns.export_logo_dir}")
    rc = run_tray(ns.host, ns.port, auto_start=(False if ns.no_autostart else None), open_browser=bool(ns.open_browser))
    if rc != 0:
        raise CliCommandError(EXIT_CONFLICT, "TRAY_START_FAILED", f"Tray exited with code {rc}")
    return CliResult(data={"exit_code": rc}, text=f"Tray exited with code {rc}")


def register_commands(subs: Any, common: Any) -> None:
    p = subs.add_parser("tray", parents=[common], help="Launch desktop system tray controller")
    p.add_argument("--host", default=None)
    p.add_argument("--port", type=int, default=None)
    p.add_argument("--no-autostart", action="store_true")
    p.add_argument("--open-browser", action="store_true")
    p.add_argument("--export-logo-dir", default=None, help="Export SVG/PNG/ICO logo assets and exit")
    p.set_defaults(handler=_cmd_tray, command_name="tray")
