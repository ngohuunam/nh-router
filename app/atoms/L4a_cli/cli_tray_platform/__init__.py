"""Public exports for L4a_cli/cli_tray_platform."""
from __future__ import annotations

from app.atoms.L4a_cli.cli_tray_platform.atom import (
    AUTOSTART_RUN_KEY,
    AUTOSTART_VALUE_NAME,
    SingleInstanceGuard,
    build_autostart_command,
    configure_tray_logging,
    copy_to_clipboard,
    is_autostart_enabled,
    open_path_in_os,
    open_settings_dialog,
    resolve_gui_python,
    set_autostart,
)

__all__ = [
    "AUTOSTART_RUN_KEY",
    "AUTOSTART_VALUE_NAME",
    "SingleInstanceGuard",
    "build_autostart_command",
    "configure_tray_logging",
    "copy_to_clipboard",
    "is_autostart_enabled",
    "open_path_in_os",
    "open_settings_dialog",
    "resolve_gui_python",
    "set_autostart",
]
