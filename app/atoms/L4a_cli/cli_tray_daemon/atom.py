"""[ATOM] L4a_cli/cli_tray_daemon — Managed uvicorn subprocess, persistent secret key, and tray config
Layer: L4a_cli
CLI: none | Tool: none
Tx: none | Inputs: TrayConfig, Path, Mapping -> Outputs: status dict | bool | Path
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx
from cryptography.fernet import Fernet

from app.config import ROOT_DIR, get_settings

_LOG_MAX_BYTES = 5 * 1024 * 1024
_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
STATUS_TEXT = {
    "running": "Đang chạy", "running_external": "Đang chạy ngoài",
    "starting": "Đang khởi động", "stopped": "Đã dừng", "error": "Lỗi khởi chạy",
}


def format_tray_status_title(snap: Mapping[str, Any], port: int, tray_version: str) -> str:
    st = str(snap.get("state", "stopped"))
    srv_ver = str((snap.get("health") or {}).get("version") or "").strip()
    st_txt = STATUS_TEXT.get(st, st)
    if srv_ver and srv_ver != tray_version:
        return f"NH Router v{srv_ver} (Tray v{tray_version}!) — {st_txt} (:{port})"
    return f"NH Router v{srv_ver or tray_version} — {st_txt} (:{port})"


def format_tray_version_line(snap: Mapping[str, Any], tray_version: str) -> str:
    health = snap.get("health") or {}
    srv_ver, rv = str(health.get("version") or "").strip(), health.get("routing_version")
    if not srv_ver:
        return f"Phiên bản: Tray v{tray_version} (Server ngoại tuyến)"
    rv_txt = f" · r{rv}" if rv is not None else ""
    if srv_ver != tray_version:
        return f"Phiên bản: Server v{srv_ver} ≠ Tray v{tray_version}{rv_txt} (cần khởi động lại)"
    return f"Phiên bản: v{srv_ver}{rv_txt} (Server & Tray khớp)"


@dataclass(frozen=True, slots=True)
class TrayConfig:
    host: str = "127.0.0.1"
    port: int = 8000
    bridge_log_level: str = "WARNING"
    allow_loopback_upstream: bool = False
    auto_start: bool = True
    tailnet_host: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.host, str) or not self.host.strip() or self.host != self.host.strip():
            raise ValueError("host must be a trimmed non-empty string")
        if isinstance(self.port, bool) or not isinstance(self.port, int) or not (1 <= self.port <= 65535):
            raise ValueError(f"port must be in 1..65535, got {self.port!r}")
        if self.bridge_log_level not in _LOG_LEVELS:
            raise ValueError(f"Invalid bridge_log_level: {self.bridge_log_level!r}")
        th = self.tailnet_host
        if not isinstance(th, str) or th != th.strip() or any(c.isspace() or c in "/:" for c in th):
            raise ValueError(f"Invalid tailnet_host: {th!r}")


def load_tray_config(data_dir: Path) -> TrayConfig:
    s = get_settings()
    d = TrayConfig(s.host, s.port, s.bridge_log_level, s.allow_loopback_upstream, True)
    path = Path(data_dir) / "tray_config.json"
    if not path.is_file():
        return d
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return d
        return TrayConfig(
            host=str(raw.get("host", d.host)).strip(),
            port=int(raw.get("port", d.port)),
            bridge_log_level=str(raw.get("bridge_log_level", d.bridge_log_level)).strip().upper() or "WARNING",
            allow_loopback_upstream=bool(raw.get("allow_loopback_upstream", d.allow_loopback_upstream)),
            auto_start=bool(raw.get("auto_start", d.auto_start)),
            tailnet_host=str(raw.get("tailnet_host", d.tailnet_host)).strip(),
        )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return d


def save_tray_config(data_dir: Path, cfg: TrayConfig) -> Path:
    target = Path(data_dir)
    target.mkdir(parents=True, exist_ok=True)
    out = target / "tray_config.json"
    out.write_text(json.dumps(asdict(cfg), indent=2) + "\n", encoding="utf-8")
    return out


def ensure_persistent_secret_key(data_dir: Path, env: Mapping[str, str] | None = None) -> tuple[str, str]:
    src = os.environ if env is None else env
    for name in ("NH_ROUTER_SECRET_KEY", "NH_MASTER_KEY", "ROUTER_MASTER_KEY"):
        if val := str(src.get(name, "") or "").strip():
            return val, "env"
    target = Path(data_dir)
    target.mkdir(parents=True, exist_ok=True)
    kf = target / ".secret_key"
    if kf.is_file() and (existing := kf.read_text(encoding="utf-8").strip()):
        return existing, "file"
    generated = Fernet.generate_key().decode("ascii")
    kf.write_text(generated, encoding="utf-8")
    if os.name == "posix":
        os.chmod(kf, 0o600)
    return generated, "file"


class ManagedRouterProcess:
    """Manage the background NH Router FastAPI server process for the tray app."""

    def __init__(
        self, cfg: TrayConfig, data_dir: Path, *,
        python_exe: str | None = None, command_override: Sequence[str] | None = None,
    ) -> None:
        self.cfg, self.data_dir = cfg, Path(data_dir)
        self.python_exe = python_exe or sys.executable
        self.command_override = tuple(command_override) if command_override else None
        self._proc: subprocess.Popen[str] | None = None
        self._last_error: str = ""

    @property
    def ui_url(self) -> str:
        h = "127.0.0.1" if self.cfg.host in {"0.0.0.0", "::", "[::]", "*"} else self.cfg.host.strip("[]")
        host_part = f"[{h}]" if ":" in h else h
        return f"http://{host_part}:{self.cfg.port}"

    @property
    def proxy_url(self) -> str:
        return f"{self.ui_url}/v1"

    @property
    def log_file(self) -> Path:
        return self.data_dir / "logs" / "nh-router.log"

    def build_env(self) -> dict[str, str]:
        env = dict(os.environ)
        key, _ = ensure_persistent_secret_key(self.data_dir, env)
        env.update({
            "NH_ROUTER_DATA_DIR": str(self.data_dir),
            "NH_ROUTER_HOST": self.cfg.host, "NH_ROUTER_PORT": str(self.cfg.port),
            "NH_ROUTER_SECRET_KEY": key, "NH_BRIDGE_LOG_LEVEL": self.cfg.bridge_log_level,
            "NH_ALLOW_LOOPBACK_UPSTREAM": "1" if self.cfg.allow_loopback_upstream else "0", "PYTHONUTF8": "1",
        })
        if self.cfg.tailnet_host and not env.get("NH_ROUTER_LOCAL_ORIGIN_REGEX", "").strip():
            env["NH_ROUTER_LOCAL_ORIGIN_REGEX"] = (
                rf"^https?://(127\.0\.0\.1|localhost|\[::1\]|{re.escape(self.cfg.tailnet_host)})(:\d+)?$"
            )
        return env

    def _local_req(self, method: str, path: str, timeout_s: float, headers: dict[str, str] | None = None) -> httpx.Response | None:
        try:
            with httpx.Client(timeout=timeout_s, trust_env=False) as client:
                return client.request(method, f"{self.ui_url}{path}", headers=headers)
        except (httpx.HTTPError, OSError):
            return None

    def probe_health(self, timeout_s: float = 0.4) -> dict[str, Any] | None:
        r = self._local_req("GET", "/health", timeout_s)
        if r is not None and r.status_code == 200:
            try:
                return payload if isinstance(payload := r.json(), dict) else {"status": "ok"}
            except ValueError:
                return None
        return None

    def reload_snapshot(self, timeout_s: float = 1.5) -> tuple[bool, str]:
        tok = get_settings().daemon_control_token
        r = self._local_req("POST", "/api/internal/reload-snapshot", timeout_s, {"X-Daemon-Token": tok})
        if r is None:
            return False, "Không kết nối được server"
        return (True, "Đã tải lại cấu hình RAM") if 200 <= r.status_code < 300 else (False, f"HTTP {r.status_code}")

    def build_uvicorn_cmd(self) -> list[str]:
        lvl = os.environ.get("NH_TRAY_LOG_LEVEL", "warning").strip().lower() or "warning"
        return [
            self.python_exe, "-m", "uvicorn", "app.main:app",
            "--host", self.cfg.host.strip("[]"), "--port", str(self.cfg.port),
            "--no-proxy-headers", "--log-level", lvl,
        ]

    def start(self) -> tuple[bool, str]:
        if self._proc is not None and self._proc.poll() is None:
            return True, str(self.status_snapshot()["state"])
        if self.command_override is None and self.probe_health(timeout_s=0.4) is not None:
            self._last_error = ""
            return True, "running_external"
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        if self.log_file.is_file() and self.log_file.stat().st_size > _LOG_MAX_BYTES:
            bak = self.log_file.with_suffix(".log.1")
            bak.unlink(missing_ok=True)
            self.log_file.replace(bak)
        self._last_error = ""
        cmd = list(self.command_override or self.build_uvicorn_cmd())
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        with self.log_file.open("a", encoding="utf-8") as fp:
            self._proc = subprocess.Popen(
                cmd, cwd=str(ROOT_DIR), env=self.build_env(),
                stdout=fp, stderr=subprocess.STDOUT, text=True, creationflags=flags,
            )
        return True, "starting"

    def stop(self, timeout_s: float = 5.0) -> bool:
        proc, self._proc, self._last_error = self._proc, None, ""
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)
        return True

    def restart(self, timeout_s: float = 5.0) -> tuple[bool, str]:
        self.stop(timeout_s=timeout_s)
        return self.start()

    def _snap(self, state: str, pid: int | None = None, managed: bool = False, health: Any = None, err: str = "") -> dict[str, Any]:
        return {
            "state": state, "url": self.ui_url, "proxy_url": self.proxy_url,
            "pid": pid, "managed": managed, "health": health, "error": err, "log_path": str(self.log_file),
        }

    def status_snapshot(self) -> dict[str, Any]:
        if self._proc is not None:
            if (rc := self._proc.poll()) is None:
                h = self.probe_health(timeout_s=0.4)
                return self._snap("running" if h is not None else "starting", self._proc.pid, True, h)
            self._proc = None
            if rc != 0:
                self._last_error = f"Server exited with code {rc}"
                return self._snap("error", err=self._last_error)
        if not self._last_error and (h := self.probe_health(timeout_s=0.4)) is not None:
            return self._snap("running_external", health=h)
        return self._snap("error" if self._last_error else "stopped", err=self._last_error)
