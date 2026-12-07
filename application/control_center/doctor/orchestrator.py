"""Doctor workflow orchestration."""

from __future__ import annotations

from pathlib import Path

from installation.context import InstallationContext, load_installation_context


def run_doctor(layout: dict[str, Path]) -> int:
    """Resolve shared installation identity and run diagnostic checks."""
    return run_with_context(load_installation_context(layout))


def run_with_context(context: InstallationContext) -> int:
    """Delegate to the existing diagnostic check collection."""
    from diagnostics.doctor import run_doctor as run_diagnostics

    return run_diagnostics(context.layout)
