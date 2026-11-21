"""Cấu hình tập trung cho NH Router (Wave 0 — <= 100 dòng)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = Path(os.environ.get("NH_ROUTER_DATA_DIR") or (ROOT_DIR / "data"))


@dataclass(frozen=True)
class Settings:
    """Thông số cấu hình runtime của NH Router."""

    app_name: str = "NH Router"
    version: str = "0.2.0"
    frontend_version: str = "0.1.0"
    db_path: Path = field(
        default_factory=lambda: Path(
            os.environ.get("NH_ROUTER_DB_PATH") or (DEFAULT_DATA_DIR / "nh_router.db")
        )
    )
    daemon_state_path: Path = field(
        default_factory=lambda: Path(
            os.environ.get("NH_ROUTER_DAEMON_FILE") or (DEFAULT_DATA_DIR / "daemon.json")
        )
    )
    log_retention_days: int = int(os.environ.get("NH_ROUTER_LOG_RETENTION_DAYS", "60"))
    audit_retention_days: int = int(os.environ.get("NH_ROUTER_AUDIT_RETENTION_DAYS", "180"))
    default_usd_to_vnd: float = float(os.environ.get("NH_ROUTER_USD_TO_VND", "25400.0"))
    max_body_size_bytes: int = int(os.environ.get("NH_ROUTER_MAX_BODY_BYTES", str(10 * 1024 * 1024)))
    stream_max_concurrency: int = int(os.environ.get("NH_ROUTER_STREAM_MAX_CONCURRENCY", "100"))
    stream_slot_wait_sec: float = float(os.environ.get("NH_ROUTER_STREAM_SLOT_WAIT_SEC", "1.0"))
    router_master_key: str = os.environ.get("ROUTER_MASTER_KEY", "")
    secret_key: str = os.environ.get("NH_ROUTER_SECRET_KEY", "")
    allow_insecure_local_upstream: bool = (
        os.environ.get("ALLOW_INSECURE_LOCAL_UPSTREAM", "false").lower() == "true"
    )
    allowed_local_upstream_hosts: tuple[str, ...] = tuple(
        h.strip().lower()
        for h in os.environ.get("ALLOWED_LOCAL_UPSTREAM_HOSTS", "").split(",")
        if h.strip()
    )
    local_origin_regex: str = os.environ.get(
        "NH_ROUTER_LOCAL_ORIGIN_REGEX",
        r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$",
    )
    daemon_control_token: str = os.environ.get("NH_ROUTER_DAEMON_TOKEN", "nh-local-daemon")


def get_settings() -> Settings:
    """Trả về cấu hình đọc từ biến môi trường hiện hành."""
    return Settings()
