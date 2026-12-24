"""Crash-safe managed backup journal."""

from .atom import JournalError, mark_recovery_required, read_journal, write_journal

__all__ = ["JournalError", "mark_recovery_required", "read_journal", "write_journal"]
