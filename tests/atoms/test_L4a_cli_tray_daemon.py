"""Unit tests for L4a_cli/cli_tray_daemon (config, secret key, and subprocess lifecycle)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import httpx
import pytest
from cryptography.fernet import Fernet

from app.atoms.L4a_cli.cli_tray_daemon import (
    ManagedRouterProcess,
    TrayConfig,
    ensure_persistent_secret_key,
    format_tray_status_title,
    format_tray_version_line,
    load_tray_config,
    save_tray_config,
)


def test_tray_config_load_save_and_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_HOST", "127.0.0.1")
    monkeypatch.setenv("NH_ROUTER_PORT", "8123")
    default_cfg = load_tray_config(tmp_path)
    assert default_cfg.host == "127.0.0.1"
    assert default_cfg.port == 8123

    custom = TrayConfig(
        host="0.0.0.0",
        port=9090,
        bridge_log_level="DEBUG",
        allow_loopback_upstream=True,
        auto_start=False,
        tailnet_host="my-pc.tailnet.example.ts.net",
    )
    saved = save_tray_config(tmp_path, custom)
    assert saved.is_file()
    assert load_tray_config(tmp_path) == custom
    monkeypatch.delenv("NH_ROUTER_LOCAL_ORIGIN_REGEX", raising=False)
    env_custom = ManagedRouterProcess(custom, tmp_path).build_env()
    import re
    rx = env_custom["NH_ROUTER_LOCAL_ORIGIN_REGEX"]
    assert re.escape("my-pc.tailnet.example.ts.net") in rx
    assert re.match(rx, "https://my-pc.tailnet.example.ts.net:8000")

    saved.write_text("{broken-json", encoding="utf-8")
    assert load_tray_config(tmp_path).port == 8123

    with pytest.raises(ValueError):
        TrayConfig(port=70000)
    with pytest.raises(ValueError):
        TrayConfig(host="  ")
    with pytest.raises(ValueError):
        TrayConfig(tailnet_host="https://bad/host")


def test_persistent_secret_key_env_and_file_persistence(tmp_path: Path) -> None:
    env_key = Fernet.generate_key().decode("ascii")
    k_env, src_env = ensure_persistent_secret_key(tmp_path, {"NH_ROUTER_SECRET_KEY": env_key})
    assert k_env == env_key and src_env == "env"

    k1, src1 = ensure_persistent_secret_key(tmp_path, {})
    assert src1 == "file"
    Fernet(k1.encode("ascii"))
    k2, src2 = ensure_persistent_secret_key(tmp_path, {})
    assert src2 == "file" and k2 == k1


def test_managed_process_lifecycle_start_stop_restart_and_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NH_ROUTER_SECRET_KEY", raising=False)
    monkeypatch.delenv("NH_MASTER_KEY", raising=False)
    monkeypatch.delenv("ROUTER_MASTER_KEY", raising=False)
    cfg = TrayConfig(host="0.0.0.0", port=19231, bridge_log_level="INFO", allow_loopback_upstream=True)
    proc = ManagedRouterProcess(
        cfg,
        tmp_path,
        command_override=[sys.executable, "-c", "import time; print('tray_child_ready', flush=True); time.sleep(30)"],
    )
    assert proc.ui_url == "http://127.0.0.1:19231"
    assert proc.proxy_url == "http://127.0.0.1:19231/v1"
    env = proc.build_env()
    assert env["NH_ROUTER_PORT"] == "19231"
    assert env["NH_ALLOW_LOOPBACK_UPSTREAM"] == "1"
    assert env["NH_ROUTER_SECRET_KEY"]
    assert "--no-proxy-headers" in proc.build_uvicorn_cmd()

    ok, state = proc.start()
    assert ok and state in {"starting", "running"}
    for _ in range(100):
        if proc.log_file.is_file() and "tray_child_ready" in proc.log_file.read_text(encoding="utf-8"):
            break
        time.sleep(0.05)
    assert "tray_child_ready" in proc.log_file.read_text(encoding="utf-8")

    ok2, state2 = proc.restart()
    assert ok2 and state2 in {"starting", "running"}
    assert proc.stop(timeout_s=3.0)
    assert proc.status_snapshot()["state"] == "stopped"

    crash = ManagedRouterProcess(
        cfg,
        tmp_path,
        command_override=[sys.executable, "-c", "import sys; print('boom', file=sys.stderr); sys.exit(2)"],
    )
    crash.start()
    for _ in range(100):
        snap = crash.status_snapshot()
        if snap["state"] == "error":
            break
        time.sleep(0.05)
    assert crash.status_snapshot()["state"] == "error"


def test_format_tray_status_and_version_line_match_mismatch_offline() -> None:
    matched = format_tray_status_title({"state": "running", "health": {"version": "0.3.1", "routing_version": 2}}, 8000, "0.3.1")
    assert matched == "NH Router v0.3.1 — Đang chạy (:8000)"
    matched_line = format_tray_version_line({"state": "running", "health": {"version": "0.3.1", "routing_version": 2}}, "0.3.1")
    assert "v0.3.1 · r2" in matched_line and "khớp" in matched_line

    mismatch = format_tray_status_title({"state": "running_external", "health": {"version": "0.3.0", "routing_version": 4}}, 8000, "0.3.1")
    assert "v0.3.0 (Tray v0.3.1!)" in mismatch
    mismatch_line = format_tray_version_line({"state": "running_external", "health": {"version": "0.3.0", "routing_version": 4}}, "0.3.1")
    assert "Server v0.3.0 ≠ Tray v0.3.1 · r4" in mismatch_line

    off_title = format_tray_status_title({"state": "stopped", "health": None}, 8000, "0.3.1")
    assert off_title == "NH Router v0.3.1 — Đã dừng (:8000)"
    off_line = format_tray_version_line({"state": "stopped", "health": None}, "0.3.1")
    assert "Tray v0.3.1 (Server ngoại tuyến)" in off_line


def test_managed_process_ipv6_ui_url_and_uvicorn_host(tmp_path: Path) -> None:
    p1 = ManagedRouterProcess(TrayConfig(host="::1", port=8000), tmp_path)
    assert p1.ui_url == "http://[::1]:8000"
    assert p1.proxy_url == "http://[::1]:8000/v1"
    assert str(httpx.URL(p1.ui_url)) == "http://[::1]:8000"
    cmd1 = p1.build_uvicorn_cmd()
    assert cmd1[cmd1.index("--host") + 1] == "::1"

    p2 = ManagedRouterProcess(TrayConfig(host="[::1]", port=8000), tmp_path)
    assert p2.ui_url == "http://[::1]:8000"
    cmd2 = p2.build_uvicorn_cmd()
    assert cmd2[cmd2.index("--host") + 1] == "::1"

    p3 = ManagedRouterProcess(TrayConfig(host="[::]", port=8000), tmp_path)
    assert p3.ui_url == "http://127.0.0.1:8000"
    cmd3 = p3.build_uvicorn_cmd()
    assert cmd3[cmd3.index("--host") + 1] == "::"
