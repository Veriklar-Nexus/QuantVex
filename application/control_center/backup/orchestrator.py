"""Backup orchestration shared by Update and Repair workflows."""

from __future__ import annotations

from pathlib import Path

from installation.context import InstallationContext


def create_pre_operation_backup(context: InstallationContext) -> Path:
    """Create a verified backup using the existing updater backup engine."""
    from update.updater import create_backup

    return create_backup(context.root, context.layout["data_root"])
