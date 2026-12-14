"""Shared host-platform identification and runtime executable layout."""
from __future__ import annotations

import platform
from dataclasses import dataclass


@dataclass(frozen=True)
class PlatformInfo:
    """Normalized host details used by runtime and update components."""

    system: str
    architecture: str
    platform_key: str
    scripts_directory: str
    python_executable: str
    uv_executable: str


def get_platform_info(
    *,
    system: str | None = None,
    machine: str | None = None,
) -> PlatformInfo:
    """Return normalized platform identity and platform-specific runtime names.

    Optional arguments make platform mapping deterministic in unit tests.
    """
    raw_system = (system if system is not None else platform.system()).casefold()
    raw_machine = (machine if machine is not None else platform.machine()).casefold()

    system_names = {"windows": "windows", "linux": "linux", "darwin": "macos", "macos": "macos"}
    machine_names = {"amd64": "x86_64", "x64": "x86_64", "aarch64": "arm64"}

    normalized_system = system_names.get(raw_system)
    if normalized_system is None:
        raise ValueError(f"Unsupported operating system: {raw_system or 'unknown'}.")

    architecture = machine_names.get(raw_machine, raw_machine)
    if not architecture:
        raise ValueError("The host architecture could not be identified.")

    windows = normalized_system == "windows"
    return PlatformInfo(
        system=normalized_system,
        architecture=architecture,
        platform_key=f"{normalized_system}-{architecture}",
        scripts_directory="Scripts" if windows else "bin",
        python_executable="python.exe" if windows else "python",
        uv_executable="uv.exe" if windows else "uv",
    )
