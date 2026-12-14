"""Native Windows process and executable behavior."""
from __future__ import annotations

from pathlib import Path

from .base import PlatformAdapter


class WindowsAdapter(PlatformAdapter):
    def executable_path(self, directory: Path, executable: str) -> Path:
        name = executable if executable.casefold().endswith(".exe") else f"{executable}.exe"
        return directory / name

    def prepare_executable(self, path: Path) -> None:
        if not path.is_file():
            raise FileNotFoundError(path)
        # Windows executable permissions are governed by the PE file and ACLs.
        # Do not attempt chmod or request elevation.
        return None

    def process_options(self) -> dict[str, object]:
        # Preserve normal console inheritance. Hiding a child window here would
        # break interactive commands and application processes.
        return {}
