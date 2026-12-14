"""Common platform adapter contract and factory."""
from __future__ import annotations

import os
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Mapping, Sequence

from core.control_center.platform_utils import PlatformInfo, get_platform_info
from .context import PlatformContext, detect_platform_context


class PlatformAdapter(ABC):
    """OS boundary for filesystem, process and console operations."""

    def __init__(self, context: PlatformContext) -> None:
        self.context = context
        self.info: PlatformInfo = get_platform_info(
            system=context.execution_os,
            machine=context.architecture,
        )

    @abstractmethod
    def executable_path(self, directory: Path, executable: str) -> Path:
        """Return an executable path using this OS's naming convention."""

    @abstractmethod
    def prepare_executable(self, path: Path) -> None:
        """Apply the minimum executable permissions required by this OS."""

    @abstractmethod
    def process_options(self) -> dict[str, object]:
        """Return safe OS-specific subprocess creation options."""

    def build_environment(self, base: Mapping[str, str] | None = None) -> dict[str, str]:
        env = dict(os.environ if base is None else base)
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        return env

    def run(
        self,
        command: Sequence[str | os.PathLike[str]],
        *,
        cwd: Path,
        env: Mapping[str, str] | None = None,
        timeout: float | None = None,
        capture_output: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [os.fspath(part) for part in command],
            cwd=os.fspath(cwd),
            env=self.build_environment(env),
            timeout=timeout,
            capture_output=capture_output,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            **self.process_options(),
        )


def get_platform_adapter(
    context: PlatformContext | None = None,
) -> PlatformAdapter:
    """Create an adapter for the OS on which Python is actually executing."""
    resolved = context or detect_platform_context()
    if resolved.execution_os == "windows":
        from .windows import WindowsAdapter
        return WindowsAdapter(resolved)
    if resolved.execution_os == "linux":
        from .linux import LinuxAdapter
        return LinuxAdapter(resolved)
    if resolved.execution_os == "macos":
        from .macos import MacOSAdapter
        return MacOSAdapter(resolved)
    raise ValueError(f"Unsupported execution platform: {resolved.execution_os}")
