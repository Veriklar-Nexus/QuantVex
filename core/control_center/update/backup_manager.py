"""Explicit placeholder for the future verified pre-update backup stage."""
from __future__ import annotations
from collections.abc import Callable

def run_backup_placeholder(progress: Callable[[str], None] | None = None) -> None:
    """Reserve the backup gate without creating or claiming a backup."""
    if progress:
        progress("Backup stage is reserved and currently skipped; rollback is unavailable.")
