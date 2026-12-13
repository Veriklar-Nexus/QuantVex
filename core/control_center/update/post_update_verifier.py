"""Verify the installed QuantVex source and pinned environment after an update."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..platform_utils import get_platform_info


class PostUpdateVerificationError(RuntimeError):
    """Raised when the updated installation does not pass verification."""


@dataclass(frozen=True)
class VerificationResult:
    product_version: str
    python_version: str
    uv_version: str
    package_check_passed: bool


def verify_updated_installation(project_root: Path) -> VerificationResult:
    root = Path(project_root).resolve(strict=True)
    env = root / "essentials/runtime"
    try:
        manifest = json.loads((env / "manifests/bootstrap_manifest.json").read_text(encoding="utf-8-sig"))
        version = json.loads((root / "core/control_center/app/version.json").read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PostUpdateVerificationError("Updated QuantVex metadata is missing or invalid.") from exc
    if not isinstance(manifest, dict) or not isinstance(version, dict) or version.get("product") != "QuantVex":
        raise PostUpdateVerificationError("Updated QuantVex metadata failed validation.")

    runtime = get_platform_info()
    python = env / "environment" / ".venv" / runtime.scripts_directory / runtime.python_executable
    uv = env / "tools/uv" / runtime.uv_executable
    lock = env / manifest.get("dependency_lock", "")
    if not python.is_file() or not uv.is_file() or not lock.is_file():
        raise PostUpdateVerificationError("The updated project runtime, uv tool, or dependency lockfile is missing.")
    try:
        py = subprocess.run([str(python), "-B", "-c", "import platform; print(platform.python_version())"], capture_output=True, text=True, timeout=15, check=False)
        uv_result = subprocess.run([str(uv), "--version"], capture_output=True, text=True, timeout=15, check=False)
        packages = subprocess.run([str(uv), "pip", "check", "--python", str(python)], capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PostUpdateVerificationError("Could not verify the updated runtime and packages.") from exc
    expected_python = manifest.get("python_version")
    expected_uv = manifest.get("uv_version")
    if not isinstance(expected_python, str) or not expected_python:
        raise PostUpdateVerificationError("The updated Python version requirement is missing or invalid.")
    if not isinstance(expected_uv, str) or not expected_uv:
        raise PostUpdateVerificationError("The updated uv version requirement is missing or invalid.")
    actual_python = py.stdout.strip()
    actual_uv = uv_result.stdout.strip()
    if py.returncode != 0 or actual_python != expected_python:
        raise PostUpdateVerificationError(f"Python verification failed: expected {expected_python}, found {actual_python}.")
    if uv_result.returncode != 0 or actual_uv != f"uv {expected_uv}":
        raise PostUpdateVerificationError(f"uv verification failed: expected {expected_uv}, found {actual_uv}.")
    if packages.returncode != 0:
        detail = (packages.stdout or packages.stderr).strip()
        raise PostUpdateVerificationError("Installed package consistency check failed. " + detail[:1200])
    return VerificationResult(
        product_version=str(version.get("version", "unknown")),
        python_version=actual_python,
        uv_version=expected_uv,
        package_check_passed=True,
    )
