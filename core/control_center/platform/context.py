"""Host and execution-context detection, including WSL."""
from __future__ import annotations

import os
import platform
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True)
class PlatformContext:
    """Distinguish the OS running Python from an optional underlying host."""

    execution_os: str
    architecture: str
    is_wsl: bool
    host_os: str | None
    wsl_version: int | None

    @property
    def platform_key(self) -> str:
        return f"{self.execution_os}-{self.architecture}"

    @property
    def host_platform_key(self) -> str | None:
        return f"{self.host_os}-{self.architecture}" if self.host_os else None


def _normalize_os(value: str) -> str:
    normalized = value.casefold()
    mapping = {"windows": "windows", "linux": "linux", "darwin": "macos", "macos": "macos"}
    try:
        return mapping[normalized]
    except KeyError as exc:
        raise ValueError(f"Unsupported operating system: {value or 'unknown'}.") from exc


def _normalize_architecture(value: str) -> str:
    normalized = value.casefold()
    mapping = {"amd64": "x86_64", "x64": "x86_64", "aarch64": "arm64"}
    normalized = mapping.get(normalized, normalized)
    if not normalized:
        raise ValueError("The host architecture could not be identified.")
    return normalized


def _looks_like_wsl(
    environ: Mapping[str, str],
    proc_version: str,
    release: str,
) -> tuple[bool, int | None]:
    marker = " ".join((proc_version, release)).casefold()
    detected = (
        "microsoft" in marker
        or "wsl" in marker
        or bool(environ.get("WSL_INTEROP"))
        or bool(environ.get("WSL_DISTRO_NAME"))
    )
    if not detected:
        return False, None
    version = 2 if "wsl2" in marker or "WSL_INTEROP" in environ else 1
    return True, version


def detect_platform_context(
    *,
    system: str | None = None,
    machine: str | None = None,
    environ: Mapping[str, str] | None = None,
    proc_version: str | None = None,
    release: str | None = None,
) -> PlatformContext:
    """Detect actual execution OS, architecture and WSL host relationship.

    Optional inputs make detection deterministic in tests. WSL is Linux for
    executable/runtime purposes; Windows remains recorded as its host OS only.
    """
    env = os.environ if environ is None else environ
    raw_system = platform.system() if system is None else system
    execution_os = _normalize_os(raw_system)
    architecture = _normalize_architecture(platform.machine() if machine is None else machine)

    if execution_os != "linux":
        return PlatformContext(execution_os, architecture, False, None, None)

    if proc_version is None:
        try:
            proc_version = Path("/proc/version").read_text(encoding="utf-8", errors="replace")
        except OSError:
            proc_version = ""
    if release is None:
        try:
            release = platform.release()
        except Exception:
            release = ""

    is_wsl, wsl_version = _looks_like_wsl(env, proc_version, release)
    return PlatformContext(
        execution_os="linux",
        architecture=architecture,
        is_wsl=is_wsl,
        host_os="windows" if is_wsl else None,
        wsl_version=wsl_version,
    )
