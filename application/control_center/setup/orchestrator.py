"""Setup lifecycle entry point."""

from __future__ import annotations

from pathlib import Path


def run_setup(layout: dict[str, Path]) -> int:
    """Delegate setup execution to its implementation module."""
    from .setup import run_setup as execute_setup

    return execute_setup(layout)
