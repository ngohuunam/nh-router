"""Unit tests for L4a_cli/cli_tray_app (menu, actions, CLI integration, logo export)."""
from __future__ import annotations

import json
import types
from pathlib import Path
from typing import Any

import pytest

import app.atoms.L4a_cli.cli_tray_app.atom as tray_app_mod
from app.atoms.L4a_cli.cli_runtime import EXIT_CONFLICT, EXIT_OK, build_parser, run_cli
from app.atoms.L4a_cli.cli_tray_app import TrayAppController, run_tray
from app.atoms.L4a_cli.cli_tray_daemon import TrayConfig, load_tray_config
from app.config import get_settings


class _FakeProcess:
    def __init__(self, cfg: TrayConfig, data_dir: Path) -> None:
        self.cfg = cfg
        self.data_dir = data_dir
        self.log_file = data_dir / "logs" / "nh-router.log"
        self.state = "stopped"
        self.calls: list[str] = []
        self.reload_result = (True, "Đã tải lại cấu hình RAM")
        self.health_payload: dict[str, Any] | None = {"status": "ok", "version": get_settings().version, "routing_version": 2}

    @property
    def ui_url(self) -> str:
        return f"http://127.0.0.1:{self.cfg.port}"

    @property
    def proxy_url(self) -> str:
        return f"{self.ui_url}/v1"

    def update_config(self, cfg: TrayConfig) -> None:
        self.cfg = cfg

    def start(self) -> tuple[bool, str]:
        self.calls.append("start")
        self.state = "running"
        return True, self.state

    def stop(self) -> bool:
        self.calls.append("stop")
        self.state = "stopped"
        return True

    def restart(self) -> tuple[bool, str]:
        self.calls.append("restart")
        self.state = "running"
        return True, self.state

    def reload_snapshot(self) -> tuple[bool, str]:
        self.calls.append("reload")
        return self.reload_result

    def probe_health(self) -> dict[str, Any] | None:
        return self.health_payload if self.state in {"running", "running_external"} else None

    def status_snapshot(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "url": self.ui_url,
            "proxy_url": self.proxy_url,
            "pid": 4321 if self.state == "running" else None,
            "managed": self.state in {"running", "starting"},
            "health": self.probe_health(),
            "error": "",
            "log_path": str(self.log_file),
        }


class _FakeReg:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get(self, name: str) -> str | None:
        return self.values.get(name)

    def set(self, name: str, value: str) -> None:
        self.values[name] = value

    def delete(self, name: str) -> None:
        self.values.pop(name, None)


class _FakeMenuItem:
    SEPARATOR = "---"

    def __init__(self, text: Any, action: Any, **kwargs: Any) -> None:
        self.text = text
        self.action = action
        self.default = kwargs.get("default", False)
        self.enabled = kwargs.get("enabled", True)
        self.checked = kwargs.get("checked")


def _fake_pystray_mod() -> Any:
    def _menu(*items: Any) -> list[Any]:
        return list(items)

    return types.SimpleNamespace(Menu=_menu, MenuItem=_FakeMenuItem)


def test_tray_controller_menu_states_and_actions(tmp_path: Path) -> None:
    cfg = TrayConfig(host="127.0.0.1", port=8899, bridge_log_level="WARNING", allow_loopback_upstream=False)
    proc = _FakeProcess(cfg, tmp_path)
    opened_urls: list[str] = []
    copied: list[str] = []
    opened_paths: list[Path] = []
    notices: list[tuple[str, str]] = []
    reg = _FakeReg()
    new_cfg = TrayConfig(host="127.0.0.1", port=8999, bridge_log_level="DEBUG", allow_loopback_upstream=True, auto_start=False)

    ctrl = TrayAppController(
        cfg=cfg,
        data_dir=tmp_path,
        process=proc,  # type: ignore[arg-type]
        browser_opener=lambda u: opened_urls.append(u) or True,
        clipboard_fn=lambda t: copied.append(t) or True,
        path_opener=lambda p: opened_paths.append(p) or True,
        settings_dialog_fn=lambda _c, icon_path=None: new_cfg,
        reg_backend=reg,
        show_autostart=True,
    )
    icon = types.SimpleNamespace(
        icon=None,
        title="",
        visible=True,
        notify=lambda msg, title="NH Router": notices.append((title, msg)),
        update_menu=lambda: None,
        stop=lambda: opened_urls.append("ICON_STOPPED"),
    )
    ctrl.attach_icon(icon)  # type: ignore[arg-type]

    menu = ctrl.build_menu(_fake_pystray_mod())
    labels = [m.text(icon) if callable(m.text) else m.text for m in menu if m != "---"]
    assert any(f"v{get_settings().version}" in x for x in labels)
    assert any("Phiên bản:" in x for x in labels)
    assert any("Mở Web UI" in x for x in labels)
    assert any("Mở NH Logs" in x for x in labels)
    assert any("Khởi động Server" in x for x in labels)
    assert any("Cấu hình" in x for x in labels)
    assert any("Tự khởi động cùng Windows" in x for x in labels)
    assert any("Thoát NH Router" in x for x in labels)

    ctrl.on_start()
    assert proc.state == "running"
    ctrl.on_open_ui()
    ctrl.on_copy_proxy_url()
    ctrl.on_reload()
    ctrl.on_doctor()
    ctrl.on_open_data_dir()
    ctrl.on_open_log()
    ctrl.on_toggle_autostart()
    assert reg.get("NHRouterTray") is not None
    ctrl.on_settings()
    assert load_tray_config(tmp_path).port == 8999
    assert "restart" in proc.calls
    assert copied == ["http://127.0.0.1:8899/v1"]
    assert tmp_path in opened_paths
    assert proc.log_file in opened_paths
    assert notices

    ctrl.on_quit()
    assert "stop" in proc.calls
    assert "ICON_STOPPED" in opened_urls


def test_nhctl_tray_cli_registration_and_logo_export(tmp_path: Path) -> None:
    parser = build_parser()
    assert "tray" in parser.format_help()

    out_dir = tmp_path / "exported_logo"
    code, env = run_cli(["--json", "tray", "--export-logo-dir", str(out_dir)], emit=False)
    assert code == EXIT_OK
    assert env["ok"] is True
    assert (out_dir / "nh-router-logo.svg").is_file()
    assert (out_dir / "nh-router-logo.png").is_file()
    assert (out_dir / "nh-router-icon.ico").is_file()
    raw_json = json.dumps(env)
    assert "nh-router-icon.ico" in raw_json


def test_run_tray_resolves_settings_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(tmp_path))
    assert get_settings().data_dir == tmp_path
    captured: dict[str, Any] = {}

    class _CaptureCtrl:
        def __init__(self, *, cfg: TrayConfig, data_dir: Path, process: Any) -> None:
            captured["cfg"] = cfg
            captured["data_dir"] = data_dir
            captured["proc_dir"] = process.data_dir

        def run(self, *, open_browser: bool = False) -> int:
            captured["open_browser"] = open_browser
            return 0

    monkeypatch.setattr(tray_app_mod, "TrayAppController", _CaptureCtrl)
    rc = run_tray(host="127.0.0.1", port=8899, open_browser=True)
    assert rc == 0
    assert captured["data_dir"] == tmp_path
    assert captured["proc_dir"] == tmp_path
    assert captured["cfg"].port == 8899
    assert captured["open_browser"] is True


def test_tray_poll_updates_menu_on_version_change_and_shows_mismatch(tmp_path: Path) -> None:
    cfg = TrayConfig(host="127.0.0.1", port=8899)
    proc = _FakeProcess(cfg, tmp_path)
    proc.state = "running"
    tray_ver = get_settings().version
    proc.health_payload = {"status": "ok", "version": tray_ver, "routing_version": 2}
    ctrl = TrayAppController(cfg=cfg, data_dir=tmp_path, process=proc)  # type: ignore[arg-type]
    menu_updates = 0
    notices: list[tuple[str, str]] = []

    def _bump_menu() -> None:
        nonlocal menu_updates
        menu_updates += 1

    icon = types.SimpleNamespace(
        icon=None,
        title="",
        visible=True,
        notify=lambda msg, title="NH Router": notices.append((title, msg)),
        update_menu=_bump_menu,
        stop=lambda: None,
    )
    ctrl.attach_icon(icon)  # type: ignore[arg-type]

    proc.health_payload = {"status": "ok", "version": "9.9.9", "routing_version": 5}
    ctrl.poll_once()
    assert menu_updates == 1
    assert f"v9.9.9 (Tray v{tray_ver}!)" in ctrl.status_title()
    assert f"Server v9.9.9 ≠ Tray v{tray_ver}" in ctrl.version_label()

    ctrl.on_doctor()
    assert any(f"v{tray_ver}" in title and "Server v9.9.9 ≠ Tray" in msg for title, msg in notices)


def test_nhctl_tray_exits_conflict_when_run_tray_returns_nonzero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tray_app_mod, "run_tray", lambda *_a, **_kw: 1)
    code_fail, env_fail = run_cli(["--json", "tray"], emit=False)
    assert code_fail == EXIT_CONFLICT
    assert env_fail["ok"] is False
    assert env_fail["error"]["code"] == "TRAY_START_FAILED"

    monkeypatch.setattr(tray_app_mod, "run_tray", lambda *_a, **_kw: 0)
    code_ok, env_ok = run_cli(["--json", "tray"], emit=False)
    assert code_ok == EXIT_OK
    assert env_ok["ok"] is True
    assert env_ok["data"]["exit_code"] == 0


def test_tray_opens_installed_nh_logs(tmp_path, monkeypatch):
    roaming = tmp_path / "Thư mục Roaming"
    monkeypatch.setenv("APPDATA", str(roaming))
    exe = roaming / "nh-logs" / "nh-logs.exe"
    exe.parent.mkdir(parents=True)
    exe.touch()
    opened = []
    cfg = TrayConfig(port=9123)
    ctrl = TrayAppController(cfg=cfg, data_dir=tmp_path, process=_FakeProcess(cfg, tmp_path),
                             path_opener=lambda path: opened.append(path) or True)
    menu = ctrl.build_menu(_fake_pystray_mod())
    assert all(item == "---" or item.text != "Mở cửa sổ Log nổi" for item in menu)
    item = next(item for item in menu if item != "---" and item.text == "Mở NH Logs")
    item.action(None, None)
    ctrl.on_quit()
    assert opened == [exe]


@pytest.mark.parametrize("failure", ["missing", "denied", "no_appdata"])
def test_tray_nh_logs_launch_error_notifies(tmp_path, monkeypatch, failure):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    if failure == "no_appdata":
        monkeypatch.delenv("APPDATA")
    def open_path(path):
        if failure == "denied":
            raise PermissionError("denied")
        assert failure == "missing"
        return False
    cfg = TrayConfig()
    ctrl = TrayAppController(cfg=cfg, data_dir=tmp_path, process=_FakeProcess(cfg, tmp_path), path_opener=open_path)
    notices = []
    ctrl.attach_icon(types.SimpleNamespace(notify=lambda msg, title: notices.append(msg)))
    menu = ctrl.build_menu(_fake_pystray_mod())
    item = next(item for item in menu if item != "---" and item.text == "Mở NH Logs")
    item.action(None, None)
    assert len(notices) == 1 and "nh-logs.exe" in notices[0]
