"""Update lifecycle entry point."""

from __future__ import annotations

from pathlib import Path

from installation.context import load_installation_context


def run_update(layout: dict[str, Path], *, development: bool = False) -> int:
    """Resolve installation identity and delegate to the update engine."""
    context = load_installation_context(layout)
    if development and not context.is_developer:
        raise RuntimeError("Development updates require a developer installation.")

    from update.updater import main as run_updater

    return run_updater(context.layout, development=development)
