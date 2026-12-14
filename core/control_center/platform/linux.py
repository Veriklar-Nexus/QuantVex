"""Linux and WSL process and executable behavior."""
from __future__ import annotations

import stat
from pathlib import Path

from .base import PlatformAdapter


class LinuxAdapter(PlatformAdapter):
    def executable_path(self, directory: Path, executable: str) -> Path:
        return directory / executable

    def prepare_executable(self, path: Path) -> None:
        if not path.is_file():
            raise FileNotFoundError(path)
        current = stat.S_IMODE(path.stat().st_mode)
        if not current & stat.S_IXUSR:
            path.chmod(current | stat.S_IXUSR)

    def process_options(self) -> dict[str, object]:
        return {}
