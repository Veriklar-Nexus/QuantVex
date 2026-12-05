"""Temporary, cross-platform entry point for first-run QuantVex setup.

The permanent setup implementation lives in application/control_center/cli.py.
This file only detects the host, delegates setup, verifies the application
environment, and removes itself after successful completion.
"""

from __future__ import annotations

import platform
import subprocess
import sys
from pathlib import Path


def detect_platform() -> tuple[str, str]:
    """Return a normalized operating-system and machine-architecture pair."""
    system = platform.system().casefold()
    machine = platform.machine().casefold()

    if system == "windows":
        operating_system = "windows"
    elif system == "linux":
        operating_system = "linux"
    elif system == "darwin":
        operating_system = "macos"
    else:
        operating_system = system or "unknown"

    architecture_aliases = {
        "amd64": "x86_64",
        "x64": "x86_64",
        "x86_64": "x86_64",
        "aarch64": "arm64",
        "arm64": "arm64",
        "armv8": "arm64",
        "x86": "x86",
        "i386": "x86",
        "i686": "x86",
    }
    return operating_system, architecture_aliases.get(machine, machine or "unknown")


def resolve_project_root() -> Path:
    """Resolve this file's parent and verify the expected QuantVex layout."""
    root = Path(__file__).resolve().parent
    required = (
        root / "README.md",
        root / "application" / "control_center" / "cli.py",
    )
    missing = [str(path.relative_to(root)) for path in required if not path.is_file()]
    if missing:
        raise RuntimeError(
            "This setup shortcut is not beside a valid QuantVex project root. "
            f"Missing: {', '.join(missing)}"
        )
    return root


def verify_application_environment(root: Path, operating_system: str) -> bool:
    """Verify that the application virtual environment can run Python."""
    if operating_system == "windows":
        environment_python = (
            root / "application" / "environment" / ".venv" / "Scripts" / "python.exe"
        )
    else:
        environment_python = (
            root / "application" / "environment" / ".venv" / "bin" / "python"
        )

    if not environment_python.is_file():
        return False

    try:
        result = subprocess.run(
            [str(environment_python), "--version"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def main() -> int:
    try:
        root = resolve_project_root()
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    operating_system, architecture = detect_platform()
    print(f"QuantVex project: {root}")
    print(f"Detected platform: {operating_system} ({architecture})")

    # The current permanent CLI still contains Windows-specific runtime
    # discovery and environment verification. Do not invoke it on other
    # platforms until their setup backends are implemented.
    if operating_system != "windows":
        print(
            "ERROR: The permanent setup backend is not yet cross-platform. "
            "Linux and macOS setup are detected but are not enabled yet. "
            "The temporary setup.py has been retained.",
            file=sys.stderr,
        )
        return 3

    installer = root / "application" / "control_center" / "cli.py"
    command = [sys.executable, str(installer), "setup"]

    print("Starting the permanent QuantVex setup...")
    try:
        result = subprocess.run(command, cwd=root, check=False)
    except OSError as exc:
        print(f"ERROR: Could not start the permanent setup: {exc}", file=sys.stderr)
        return 4

    if result.returncode != 0:
        print(
            f"ERROR: Permanent setup failed with exit code {result.returncode}. "
            "The temporary setup.py has been retained for retry.",
            file=sys.stderr,
        )
        return result.returncode or 1

    if not verify_application_environment(root, operating_system):
        print(
            "ERROR: Setup returned success, but the application virtual "
            "environment did not pass verification. setup.py has been retained.",
            file=sys.stderr,
        )
        return 5

    shortcut = Path(__file__).resolve()
    try:
        shortcut.unlink()
    except OSError as exc:
        print(
            "WARNING: Setup succeeded and the application environment is ready, "
            f"but the temporary shortcut could not be deleted: {exc}",
            file=sys.stderr,
        )
        return 6

    print("QuantVex setup completed and the application environment was verified.")
    print("The temporary root setup.py shortcut has been removed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
