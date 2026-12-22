"""CLI shortcut for opening the separately installed NH Logs application."""
from .atom import NhLogsOpenError, register_commands, run_flying_logs

__all__ = ["NhLogsOpenError", "register_commands", "run_flying_logs"]
