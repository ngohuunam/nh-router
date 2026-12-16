"""Runtime configuration for NH Router (v0.3.6-greenfield)."""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import app

ROOT_DIR = Path(__file__).resolve().parent.parent
_VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


def _env_first(*names: str, default: str = "") -> str:
    for name in names:
        raw = os.environ.get(name)
        if raw is not None and raw.strip():
            return raw.strip()
    return default


def _env_bool(*names: str, default: bool = False) -> bool:
    val = _env_first(*names)
    return val.lower() in {"1", "true", "yes", "on"} if val else default


def _env_int(*names: str, default: int) -> int:
    val = _env_first(*names)
    if not val:
        return default
    try:
        return int(val)
    except ValueError as exc:
        raise ValueError(f"Invalid integer for {'/'.join(names)}: {val!r}") from exc


def _env_float(*names: str, default: float) -> float:
    val = _env_first(*names)
    if not val:
        return default
    try:
        num = float(val)
    except ValueError as exc:
        raise ValueError(f"Invalid float for {'/'.join(names)}: {val!r}") from exc
    if not math.isfinite(num):
        raise ValueError(f"Non-finite float for {'/'.join(names)}: {val!r}")
    return num


def _env_csv(*names: str) -> tuple[str, ...]:
    val = _env_first(*names)
    return tuple(item.strip().lower() for item in val.split(",") if item.strip()) if val else ()


def _env_clients(name: str, default: str = "") -> tuple[str, ...]:
    raw = os.environ.get(name)
    val = default if raw is None else raw
    return tuple(item.strip() for item in val.split(",") if item.strip() and item.strip().lower() != "off" and "*" not in item)


def _cold_resume_clients() -> tuple[str, ...]:
    if "NH_RESPONSES_COLD_RESUME_CLIENTS" in os.environ:
        return _env_clients("NH_RESPONSES_COLD_RESUME_CLIENTS")
    return () if "NH_RESPONSES_REPLAY_CLIENTS" in os.environ else ("cli-zcode",)


def _default_data_dir() -> Path:
    return Path(_env_first("NH_ROUTER_DATA_DIR") or (ROOT_DIR / "data"))


def _default_db_path() -> Path:
    raw = _env_first("NH_ROUTER_DB", "NH_ROUTER_DB_PATH")
    return Path(raw) if raw else (_default_data_dir() / "nh_router.db")


def _default_daemon_state_path() -> Path:
    raw = _env_first("NH_ROUTER_DAEMON_FILE")
    return Path(raw) if raw else (_default_data_dir() / "daemon.json")


def _default_ui_users_path() -> Path:
    raw = _env_first("NH_ROUTER_UI_USERS_FILE")
    return Path(raw) if raw else (_default_data_dir() / "ui_users.json")


def _default_ui_dist_dir() -> Path:
    raw = _env_first("NH_ROUTER_UI_DIST_DIR")
    return Path(raw) if raw else (ROOT_DIR / "ui" / "dist")


@dataclass(frozen=True)
class Settings:
    app_name: str = "NH Router"
    version: str = app.__version__
    frontend_version: str = app.__version__
    data_dir: Path = field(default_factory=_default_data_dir)
    db_path: Path = field(default_factory=_default_db_path)
    daemon_state_path: Path = field(default_factory=_default_daemon_state_path)
    ui_users_path: Path = field(default_factory=_default_ui_users_path)
    ui_dist_dir: Path = field(default_factory=_default_ui_dist_dir)
    host: str = field(default_factory=lambda: _env_first("NH_ROUTER_HOST", default="127.0.0.1"))
    port: int = field(default_factory=lambda: _env_int("NH_ROUTER_PORT", default=8000))
    secret_key: str = field(default_factory=lambda: _env_first("NH_ROUTER_SECRET_KEY", "NH_MASTER_KEY", "ROUTER_MASTER_KEY"))
    router_master_key: str = field(default_factory=lambda: _env_first("ROUTER_MASTER_KEY", "NH_MASTER_KEY"))
    allow_loopback_upstream: bool = field(
        default_factory=lambda: _env_bool("NH_ALLOW_LOOPBACK_UPSTREAM", "ALLOW_LOOPBACK_UPSTREAM", "ALLOW_INSECURE_LOCAL_UPSTREAM", default=False)
    )
    allowed_local_upstream_hosts: tuple[str, ...] = field(default_factory=lambda: _env_csv("ALLOWED_LOCAL_UPSTREAM_HOSTS"))
    passthrough_mock_headers: bool = field(default_factory=lambda: _env_bool("NH_PASSTHROUGH_MOCK_HEADERS", default=False))
    daemon_control_token: str = field(default_factory=lambda: _env_first("NH_ROUTER_DAEMON_TOKEN", default="nh-local-daemon"))
    local_origin_regex: str = field(
        default_factory=lambda: _env_first("NH_ROUTER_LOCAL_ORIGIN_REGEX", default=r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$")
    )
    log_retention_days: int = field(default_factory=lambda: _env_int("NH_ROUTER_LOG_RETENTION_DAYS", default=60))
    audit_retention_days: int = field(default_factory=lambda: _env_int("NH_ROUTER_AUDIT_RETENTION_DAYS", default=180))
    default_usd_to_vnd: float = field(default_factory=lambda: _env_float("NH_ROUTER_USD_TO_VND", default=25400.0))
    max_body_size_bytes: int = field(default_factory=lambda: _env_int("NH_ROUTER_MAX_BODY_BYTES", default=10 * 1024 * 1024))
    stream_max_concurrency: int = field(default_factory=lambda: _env_int("NH_ROUTER_STREAM_MAX_CONCURRENCY", default=100))
    stream_slot_wait_sec: float = field(default_factory=lambda: _env_float("NH_ROUTER_STREAM_SLOT_WAIT_SEC", default=1.0))
    upstream_read_timeout_sec: float = field(
        default_factory=lambda: _env_float("NH_ROUTER_UPSTREAM_READ_TIMEOUT", default=300.0)
    )
    stream_recovery_policies_json: str = field(
        default_factory=lambda: _env_first('NH_STREAM_RECOVERY_POLICIES', default='[]')
    )
    session_continuity_json: str = field(default_factory=lambda: _env_first('NH_SESSION_CONTINUITY', default='{}'))
    responses_replay_clients: tuple[str, ...] = field(default_factory=lambda: _env_clients("NH_RESPONSES_REPLAY_CLIENTS", "cli-dsh"))
    # An absent cold-resume variable keeps the legacy precedence; an explicit value wins.
    responses_cold_resume_clients: tuple[str, ...] = field(default_factory=_cold_resume_clients)
    responses_replay_fallback_clients: tuple[str, ...] = field(default_factory=lambda: _env_clients("NH_RESPONSES_REPLAY_FALLBACK_CLIENTS"))
    bridge_log_level: str = field(default_factory=lambda: _env_first("NH_BRIDGE_LOG_LEVEL", default="WARNING").upper())
    max_db_mb: int = field(default_factory=lambda: _env_int("NH_ROUTER_MAX_DB_MB", default=512))
    diag_debug_retention_days: int = field(default_factory=lambda: _env_int("NH_DIAG_DEBUG_RETENTION_DAYS", default=7))
    log_queue_maxsize: int = field(default_factory=lambda: _env_int("NH_LOG_QUEUE_MAXSIZE", default=2048))
    log_file_max_bytes: int = field(default_factory=lambda: _env_int("NH_LOG_FILE_MAX_BYTES", default=10 * 1024 * 1024))
    log_file_backups: int = field(default_factory=lambda: _env_int("NH_LOG_FILE_BACKUPS", default=5))

    def __post_init__(self) -> None:
        if isinstance(self.port, bool) or not (1 <= self.port <= 65535):
            raise ValueError(f"port must be in 1..65535, got {self.port!r}")
        for name in ("log_retention_days", "audit_retention_days", "max_body_size_bytes", "stream_max_concurrency"):
            val = getattr(self, name)
            if isinstance(val, bool) or val <= 0:
                raise ValueError(f"{name} must be > 0, got {val!r}")
        for name, minimum in (
            ("max_db_mb", 32),
            ("diag_debug_retention_days", 1),
            ("log_queue_maxsize", 128),
            ("log_file_max_bytes", 1024 * 1024),
            ("log_file_backups", 1),
        ):
            val = getattr(self, name)
            if isinstance(val, bool) or val < minimum:
                raise ValueError(f"{name} must be >= {minimum}, got {val!r}")
        if isinstance(self.default_usd_to_vnd, bool) or not math.isfinite(self.default_usd_to_vnd) or self.default_usd_to_vnd <= 0:
            raise ValueError(f"default_usd_to_vnd must be > 0, got {self.default_usd_to_vnd!r}")
        if isinstance(self.stream_slot_wait_sec, bool) or not math.isfinite(self.stream_slot_wait_sec) or self.stream_slot_wait_sec < 0:
            raise ValueError(f"stream_slot_wait_sec must be >= 0, got {self.stream_slot_wait_sec!r}")
        if (
            isinstance(self.upstream_read_timeout_sec, bool)
            or not math.isfinite(self.upstream_read_timeout_sec)
            or self.upstream_read_timeout_sec <= 0
        ):
            raise ValueError(
                f"upstream_read_timeout_sec must be > 0, got {self.upstream_read_timeout_sec!r}"
            )
        if self.bridge_log_level not in _VALID_LOG_LEVELS:
            raise ValueError(f"bridge_log_level must be one of {sorted(_VALID_LOG_LEVELS)}, got {self.bridge_log_level!r}")
        try:
            re.compile(self.local_origin_regex)
        except re.error as exc:
            raise ValueError(f"Invalid local_origin_regex: {exc}") from exc

    @property
    def allow_insecure_local_upstream(self) -> bool:
        return self.allow_loopback_upstream


def get_settings() -> Settings:
    return Settings()
