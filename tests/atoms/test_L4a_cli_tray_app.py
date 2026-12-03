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
    assert any("Mở cửa sổ Log nổi" in x for x in labels)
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


def test_tray_flying_menu_launch_and_quit_cleanup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    events = []

    class FakeFlying:
        def __init__(self, url_provider):
            self.url_provider = url_provider

        def show(self):
            events.append(("show", self.url_provider()))

        def close(self):
            events.append("close")

    monkeypatch.setattr(tray_app_mod, "FlyingLogProcess", FakeFlying)
    cfg = TrayConfig(port=9123)
    ctrl = TrayAppController(cfg=cfg, data_dir=tmp_path, process=_FakeProcess(cfg, tmp_path))
    menu = ctrl.build_menu(_fake_pystray_mod())
    item = next(item for item in menu if item != "---" and item.text == "Mở cửa sổ Log nổi")
    item.action(None, None)
    ctrl._proc.cfg = TrayConfig(port=9124)
    item.action(None, None)
    ctrl.on_quit()
    assert events == [("show", "http://127.0.0.1:9123"), ("show", "http://127.0.0.1:9124"), "close"]


def test_tray_missing_native_executable_notifies_without_callback_exception(tmp_path, monkeypatch):
    monkeypatch.setenv("NH_FLYING_LOGS_EXE", str(tmp_path / "missing.exe"))
    cfg = TrayConfig()
    ctrl = TrayAppController(cfg=cfg, data_dir=tmp_path, process=_FakeProcess(cfg, tmp_path))
    notices = []
    ctrl.attach_icon(types.SimpleNamespace(notify=lambda msg, title: notices.append(msg)))
    menu = ctrl.build_menu(_fake_pystray_mod())
    item = next(item for item in menu if item != "---" and item.text == "Mở cửa sổ Log nổi")
    item.action(None, None)
    assert notices and "NH_FLYING_LOGS_EXE" in notices[0]


def test_real_tray_flying_wrapper_tracks_settings_endpoint_and_failure(tmp_path, monkeypatch):
    import app.atoms.L4a_cli.cli_flying_app.atom as flying
    from types import SimpleNamespace
    calls, children, saved, notices = [], [], [], []
    fail_next = [False]
    def spawn(url):
        calls.append(url)
        if fail_next[0]:
            fail_next[0] = False
            raise flying.NativeLaunchError("safe launch failure")
        state = {"running": True, "terminated": 0, "waits": []}
        def terminate():
            state["terminated"] += 1
            state["running"] = False
        child = SimpleNamespace(poll=lambda: None if state["running"] else 0,
                                terminate=terminate, wait=lambda timeout: state["waits"].append(timeout))
        children.append(state)
        return child
    monkeypatch.setattr(flying, "launch_native", spawn)
    monkeypatch.setattr(tray_app_mod, "save_tray_config", lambda directory, cfg: saved.append((directory, cfg)))
    cfg, new_cfg = TrayConfig(port=9123), TrayConfig(port=9124)
    router = _FakeProcess(cfg, tmp_path)
    router.state = "running"
    ctrl = TrayAppController(cfg=cfg, data_dir=tmp_path, process=router,
                             settings_dialog_fn=lambda *a, **kw: new_cfg)
    ctrl.attach_icon(SimpleNamespace(notify=lambda message, title: notices.append(message),
                                     update_menu=lambda: None, stop=lambda: None))
    ctrl.on_flying_logs()
    ctrl.on_flying_logs()
    assert calls == ["http://127.0.0.1:9123"]
    ctrl.on_settings()
    assert saved == [(tmp_path, new_cfg)] and router.calls == ["restart"]
    ctrl.on_flying_logs()
    assert calls == ["http://127.0.0.1:9123", "http://127.0.0.1:9124"]
    assert children[0]["terminated"] == 1 and children[0]["waits"] == [2.0]
    children[-1]["running"] = False
    ctrl.on_flying_logs()
    assert len(calls) == 3 and children[1]["terminated"] == 0
    router.cfg = TrayConfig(port=9125)
    fail_next[0] = True
    ctrl.on_flying_logs()
    assert notices[-1] == "safe launch failure" and ctrl._flying._proc is None
    assert children[-1]["terminated"] == 1
    ctrl.on_flying_logs()
    assert calls[-1] == "http://127.0.0.1:9125"
    ctrl.on_quit()
    ctrl._flying.close()
    assert children[-1]["terminated"] == 1 and router.calls[-1] == "stop"
