"""Temporary validation staging for logical backup archives."""

from .atom import StagedBackup, StagingError, stage_archive

__all__ = ["StagedBackup", "StagingError", "stage_archive"]
