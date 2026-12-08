"""Temporary first-run bootstrap for QuantVex.

The permanent setup implementation remains in application/control_center.
This file only locates the bundled Python, delegates setup, and removes
itself after a successful setup.
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from pathlib import Path


def platform_key() -> tuple[str, str]:
    system = platform.system().casefold()
    operating_system = {
        "windows": "windows",
        "linux": "linux",
        "darwin": "macos",
    }.get(system, system)
    machine = platform.machine().casefold()
    architecture = {
        "amd64": "x86_64",
        "x64": "x86_64",
        "x86_64": "x86_64",
        "aarch64": "arm64",
        "arm64": "arm64",
        "armv8": "arm64",
    }.get(machine, machine)
    return operating_system, architecture


def find_bundled_python(root: Path) -> Path | None:
    operating_system, architecture = platform_key()
    python_root = root / "application" / "environment" / "python"
    executable = "python.exe" if operating_system == "windows" else "python"
    pattern = f"cpython-*-{operating_system}-{architecture}-none"
    candidates = sorted(python_root.glob(pattern), reverse=True)
    for directory in candidates:
        candidate = directory / executable
        if directory.is_dir() and not directory.is_symlink() and candidate.is_file():
            return candidate
    return None


def main() -> int:
    bootstrap = Path(__file__).resolve()
    root = bootstrap.parent
    setup_cli = root / "application" / "control_center" / "cli.py"
    if not setup_cli.is_file():
        print("QuantVex setup files are missing. Please check the project files.")
        return 2

    bundled_python = find_bundled_python(root)
    if bundled_python is None:
        operating_system, architecture = platform_key()
        print(
            "A compatible bundled Python runtime was not found "
            f"for {operating_system}/{architecture}."
        )
        print("Please restore the matching QuantVex runtime and try again.")
        return 2

    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["PYTHONNOUSERSITE"] = "1"

    print("Starting QuantVex first-time setup...")
    try:
        result = subprocess.run(
            [str(bundled_python), str(setup_cli), "setup"],
            cwd=root,
            env=environment,
            check=False,
        )
    except OSError as exc:
        print(f"QuantVex setup could not be started: {exc}")
        return 2

    if result.returncode != 0:
        print()
        print("Setup did not complete. This bootstrap has been kept so you can retry.")
        return result.returncode

    try:
        bootstrap.unlink()
    except OSError as exc:
        print()
        print(f"Setup succeeded, but the temporary bootstrap could not remove itself: {exc}")
        return 1

    print()
    print("First-time setup completed. The temporary bootstrap has removed itself.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
