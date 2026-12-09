#!/usr/bin/env python3
# ============================================================
# QuantVex Universal Bootstrap - Pure Python Implementation
# Called by bootstrap.cmd (Windows) and bootstrap (POSIX)
# ============================================================

"""
QuantVex Universal Bootstrap
============================

Pure Python bootstrap logic for provisioning QuantVex components.
This module is invoked by the platform-specific wrappers after
they have downloaded and verified a minimal bootstrap Python.

Invocation:
  Windows: bootstrap.cmd -> downloads bootstrap Python -> python bootstrap.py
  Linux/macOS: ./bootstrap -> downloads bootstrap Python -> python bootstrap.py
  Direct: python bootstrap.py (if Python already available)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# ============================================================
# Platform Detection
# ============================================================


@dataclass(frozen=True, slots=True)
class PlatformInfo:
    operating_system: str  # windows, linux, macos
    architecture: str  # x86_64, arm64
    platform_key: str  # windows-x86_64, linux-x86_64, etc.

    @property
    def is_windows(self) -> bool:
        return self.operating_system == "windows"

    @property
    def is_posix(self) -> bool:
        return self.operating_system in ("linux", "macos")

    @property
    def executable_suffix(self) -> str:
        return ".exe" if self.is_windows else ""

    @property
    def archive_extensions(self) -> list[str]:
        if self.is_windows:
            return [".zip"]
        return [".tar.gz", ".tar.xz", ".tgz", ".txz"]


def detect_platform() -> PlatformInfo:
    """Detect the current operating system and architecture."""
    system = platform.system().lower()
    machine = platform.machine().lower()

    os_map = {
        "windows": "windows",
        "linux": "linux",
        "darwin": "macos",
    }
    arch_map = {
        "amd64": "x86_64",
        "x64": "x86_64",
        "x86_64": "x86_64",
        "aarch64": "arm64",
        "arm64": "arm64",
        "armv8": "arm64",
    }

    operating_system = os_map.get(system, system)
    architecture = arch_map.get(machine, machine)
    platform_key = f"{operating_system}-{architecture}"

    return PlatformInfo(operating_system, architecture, platform_key)


# ============================================================
# Project Root Discovery
# ============================================================


def find_project_root(start: Path) -> Path:
    """Locate the QuantVex project root by walking up from start directory."""
    current = start.resolve()
    while current != current.parent:
        if (current / "README.md").is_file() and (
            current / "application" / "control_center" / "cli.py"
        ).is_file():
            return current
        current = current.parent
    raise RuntimeError(
        "Not inside a QuantVex project. "
        "Run bootstrap from the project root or a subdirectory."
    )


# ============================================================
# Manifest Loading
# ============================================================


@dataclass(frozen=True, slots=True)
class ComponentSpec:
    """Specification for a single component to provision."""

    name: str
    component_type: str  # runtime, tool, dependency
    version: str
    platform_key: str
    url: str
    sha256: str
    archive_format: str
    extraction: str
    install_dir: str
    executable_name: str
    executable_path: str = ""
    verification_command: list[str] = field(default_factory=list)
    expected_version_output: str = ""
    mandatory: bool = True
    production: bool = True
    license: str = ""
    official_source: str = ""
    subdirectory_pattern: str = ""
    build_instructions: dict[str, Any] = field(default_factory=dict)


def load_runtime_manifest(
    project_root: Path, platform_key: str
) -> ComponentSpec | None:
    """Load Python runtime specification for the current platform."""
    manifest_path = (
        project_root
        / "application"
        / "environment"
        / "manifests"
        / "runtime_manifest.json"
    )
    if not manifest_path.is_file():
        return None

    with manifest_path.open("r", encoding="utf-8") as f:
        manifest = json.load(f)

    platforms = manifest.get("platforms", {})
    platform_spec = platforms.get(platform_key)
    if not platform_spec:
        return None

    extraction = platform_spec.get("extraction", "direct")
    if extraction == "build":
        # Building from source not supported in bootstrap
        return None
    if extraction == "deferred":
        # Platform not yet supported (Linux/macOS PKG extraction)
        print(f"ERROR: {platform_key} runtime provisioning is not yet supported.")
        print("       Linux/macOS require build tools for source extraction.")
        return None

    # Install directory is under application/environment/python/
    base_dir = "application/environment/python"
    runtime_dir = platform_spec["install_dir_pattern"].format(
        version=manifest.get("version", "unknown")
    )
    install_dir = f"{base_dir}/{runtime_dir}"

    return ComponentSpec(
        name="python",
        component_type="runtime",
        version=manifest.get("version", "unknown"),
        platform_key=platform_key,
        url=platform_spec["url"],
        sha256=platform_spec["sha256"],
        archive_format=platform_spec["archive_format"],
        extraction=platform_spec["extraction"],
        install_dir=install_dir,
        executable_name=platform_spec["executable_path"],
        executable_path=platform_spec["executable_path"],
        mandatory=platform_spec.get("mandatory", True),
        production=platform_spec.get("production", True),
        license=platform_spec.get("license", ""),
        official_source=manifest.get("official_source", ""),
    )


def load_tools_manifest(project_root: Path, platform_key: str) -> list[ComponentSpec]:
    """Load tool specifications for the current platform."""
    manifest_path = (
        project_root
        / "application"
        / "environment"
        / "manifests"
        / "tools_manifest.json"
    )
    if not manifest_path.is_file():
        return []

    with manifest_path.open("r", encoding="utf-8") as f:
        manifest = json.load(f)

    specs = []
    for tool_name, tool_data in manifest.get("tools", {}).items():
        platform_spec = tool_data.get("platforms", {}).get(platform_key)
        if not platform_spec:
            continue

        # Install directory is under application/environment/tools/
        base_dir = "application/environment/tools"
        install_dir = f"{base_dir}/{platform_spec['install_dir']}"

        specs.append(
            ComponentSpec(
                name=tool_name,
                component_type="tool",
                version=tool_data.get("version", "unknown"),
                platform_key=platform_key,
                url=platform_spec["url"],
                sha256=platform_spec["sha256"],
                archive_format=platform_spec["archive_format"],
                extraction=platform_spec["extraction"],
                install_dir=install_dir,
                executable_name=platform_spec["executable_name"],
                executable_path=platform_spec["executable_name"],
                verification_command=platform_spec.get("verification_command", []),
                expected_version_output=platform_spec.get(
                    "expected_version_output", ""
                ),
                mandatory=tool_data.get("mandatory", True),
                production=tool_data.get("production", True),
                license=tool_data.get("license", ""),
                official_source=tool_data.get("official_source", ""),
            )
        )

    return specs


def load_dependencies_manifest(project_root: Path) -> dict[str, Any]:
    """Load dependencies manifest for cache and download paths."""
    manifest_path = (
        project_root
        / "application"
        / "environment"
        / "manifests"
        / "dependencies_manifest.json"
    )
    if not manifest_path.is_file():
        return {}

    with manifest_path.open("r", encoding="utf-8") as f:
        return json.load(f)


# ============================================================
# Download and Verification
# ============================================================


class DownloadError(RuntimeError):
    """Raised when a download fails."""


class VerificationError(RuntimeError):
    """Raised when checksum verification fails."""


def compute_sha256(path: Path) -> str:
    """Compute SHA256 hash of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_file(url: str, destination: Path, timeout: int = 120) -> None:
    """Download a file with progress indication."""
    destination.parent.mkdir(parents=True, exist_ok=True)

    request = urllib.request.Request(
        url, headers={"User-Agent": "QuantVex-Bootstrap/1.0"}
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            total_size = response.headers.get("Content-Length")
            if total_size:
                total_size = int(total_size)
                print(f"  Downloading {total_size / 1024 / 1024:.1f} MB...")

            downloaded = 0
            with destination.open("wb") as out:
                while chunk := response.read(1024 * 1024):
                    out.write(chunk)
                    downloaded += len(chunk)
                    if total_size:
                        percent = downloaded * 100 // total_size
                        print(f"  Progress: {percent}%", end="\r")

            if total_size:
                print("  Progress: 100% - Done.")
    except urllib.error.HTTPError as e:
        raise DownloadError(f"HTTP {e.code}: {e.reason}") from e
    except urllib.error.URLError as e:
        raise DownloadError(f"Network error: {e.reason}") from e
    except TimeoutError:
        raise DownloadError("Download timed out") from None


def verify_checksum(path: Path, expected_sha256: str) -> None:
    """Verify file SHA256 checksum."""
    if expected_sha256 == "REPLACE_WITH_ACTUAL_SHA256":
        print(
            "  WARNING: Checksum not configured (placeholder). Skipping verification."
        )
        return

    actual = compute_sha256(path)
    if actual.lower() != expected_sha256.lower():
        raise VerificationError(
            f"Checksum mismatch for {path.name}\n"
            f"  Expected: {expected_sha256}\n"
            f"  Actual:   {actual}"
        )
    print(f"  Checksum verified: {actual[:16]}...")


# ============================================================
# Extraction
# ============================================================


def extract_archive(archive_path: Path, destination: Path, spec: ComponentSpec) -> None:
    """Extract archive based on format and extraction method."""
    destination.mkdir(parents=True, exist_ok=True)

    if spec.archive_format == "zip":
        with zipfile.ZipFile(archive_path, "r") as zf:
            # Security: validate all paths before extraction
            for member in zf.infolist():
                member_path = (destination / member.filename).resolve()
                if not member_path.is_relative_to(destination.resolve()):
                    raise RuntimeError(
                        f"Path traversal attempt in archive: {member.filename}"
                    )
            zf.extractall(destination)

    elif spec.archive_format in ("tar.gz", "tgz", "tar.xz", "txz"):
        mode = "r:gz" if spec.archive_format in ("tar.gz", "tgz") else "r:xz"
        with tarfile.open(archive_path, mode) as tf:
            # Security: validate all paths before extraction
            for member in tf.getmembers():
                member_path = (destination / member.name).resolve()
                if not member_path.is_relative_to(destination.resolve()):
                    raise RuntimeError(
                        f"Path traversal attempt in archive: {member.name}"
                    )
            tf.extractall(destination)

    else:
        raise RuntimeError(f"Unsupported archive format: {spec.archive_format}")

    # Handle subdirectory extraction
    if spec.extraction == "subdirectory" and spec.subdirectory_pattern:
        subdir = destination / spec.subdirectory_pattern
        if subdir.is_dir():
            # Move contents up one level
            for item in subdir.iterdir():
                shutil.move(str(item), str(destination / item.name))
            subdir.rmdir()


# ============================================================
# Component Provisioning
# ============================================================


@dataclass(frozen=True, slots=True)
class ProvisionedComponent:
    """Result of provisioning a component."""

    spec: ComponentSpec
    install_path: Path
    executable_path: Path
    version_output: str = ""


def provision_component(
    project_root: Path, spec: ComponentSpec, downloads_dir: Path, force: bool = False
) -> ProvisionedComponent:
    """Download, verify, extract, and install a component."""
    install_path = project_root / spec.install_dir
    executable_path = install_path / spec.executable_path
    _assert_project_local_path(project_root, install_path)
    _assert_project_local_path(project_root, downloads_dir)

    def verify_installed_component() -> str | None:
        command = spec.verification_command or (
            ["--version"]
            if spec.component_type in {"runtime", "tool"}
            else []
        )
        if spec.component_type == "runtime":
            default_expected = f"Python {spec.version}"
        elif spec.component_type == "tool":
            default_expected = f"{spec.name} {spec.version}"
        else:
            default_expected = ""
        expected = spec.expected_version_output or default_expected
        if not command:
            return "" if spec.component_type != "runtime" else None
        try:
            result = subprocess.run(
                [str(executable_path)] + command,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired, subprocess.SubprocessError):
            return None
        output = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
        if result.returncode != 0 or (expected and expected not in output):
            return None
        return output.strip()

    # Reuse only an executable whose pinned version is positively verified.
    if not force and executable_path.is_file():
        verified_output = verify_installed_component()
        if verified_output is not None:
            print(f"  {spec.name} {spec.version} already installed and verified.")
            return ProvisionedComponent(spec, install_path, executable_path, verified_output)

    print(f"Provisioning {spec.name} {spec.version} for {spec.platform_key}...")

    # Download
    archive_name = Path(spec.url).name
    archive_path = downloads_dir / archive_name
    _assert_project_local_path(project_root, archive_path)

    if archive_path.is_file():
        print(f"  Using cached download: {archive_name}")
    else:
        download_file(spec.url, archive_path)

    # Verify
    verify_checksum(archive_path, spec.sha256)

    # Extract to temporary location first
    temp_root = project_root / "application" / "environment" / "temp"
    _assert_project_local_path(project_root, temp_root)
    temp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=f"qv-{spec.name}-",
        dir=temp_root,
    ) as tmpdir:
        tmp_extract = Path(tmpdir) / "extract"
        extract_archive(archive_path, tmp_extract, spec)

        # Find the actual content (handle single top-level directory)
        contents = list(tmp_extract.iterdir())
        if len(contents) == 1 and contents[0].is_dir():
            source_dir = contents[0]
        else:
            source_dir = tmp_extract

        # Remove existing installation
        if install_path.exists():
            shutil.rmtree(install_path)

        # Move to final location
        install_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source_dir), str(install_path))

    # Verify installation
    if not executable_path.is_file():
        raise RuntimeError(
            f"Installation failed: executable not found at {executable_path}"
        )

    # A downloaded mandatory component is not successful until its pinned
    # version has been executed and positively verified.
    version_output = verify_installed_component()
    if version_output is None:
        raise RuntimeError(
            f"{spec.name} installation did not pass its pinned version check "
            f"(expected {spec.expected_version_output or spec.version})."
        )
    if version_output:
        print(f"  Verified: {version_output}")

    print(f"  {spec.name} {spec.version} installed and verified successfully.")
    return ProvisionedComponent(spec, install_path, executable_path, version_output)


# ============================================================
# Virtual Environment Creation
# ============================================================


def _is_reparse_point(path: Path) -> bool:
    """Detect symlinks and Windows reparse points, including junctions."""
    try:
        if path.is_symlink() or os.path.islink(path):
            return True
        if os.name != "nt":
            return False
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        get_attributes = kernel32.GetFileAttributesW
        get_attributes.argtypes = [wintypes.LPCWSTR]
        get_attributes.restype = wintypes.DWORD
        attributes = get_attributes(str(path))
        invalid = 0xFFFFFFFF
        if attributes == invalid:
            error = ctypes.get_last_error()
            # Missing paths are not reparse points; other errors fail closed.
            if error in (2, 3):
                return False
            raise OSError(error, "GetFileAttributesW failed", str(path))
        return bool(attributes & 0x400)  # FILE_ATTRIBUTE_REPARSE_POINT
    except OSError:
        raise
    except Exception as exc:
        raise RuntimeError(f"Could not safely inspect path {path}: {exc}") from exc


def _assert_project_local_path(project_root: Path, target: Path) -> Path:
    """Require a target below the project root with no reparse-point ancestors."""
    root = project_root.resolve()
    candidate = Path(os.path.abspath(target))
    try:
        relative = candidate.relative_to(root)
    except ValueError as exc:
        raise RuntimeError(f"Security error: path is outside the project root: {target}") from exc

    current = root
    if _is_reparse_point(current):
        raise RuntimeError(f"Security error: project root is a reparse point: {current}")
    for part in relative.parts:
        current = current / part
        if _is_reparse_point(current):
            raise RuntimeError(
                f"Security error: refusing to use reparse point in project path: {current}"
            )
    # Resolve existing parents and ensure resolution has not escaped the root.
    resolved = candidate.resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise RuntimeError(f"Security error: resolved path escapes project root: {target}") from exc
    return candidate


def create_virtual_environment(
    python_exe: Path,
    venv_path: Path,
    uv_exe: Path,
    project_root: Path | None = None,
) -> None:
    """Create/reuse the application venv only at its approved project-local path."""
    if project_root is None:
        raise RuntimeError("Project root must be supplied for safe virtual-environment creation.")
    root = project_root.resolve()
    expected_paths = {
        (root / "application" / "environment" / ".venv").absolute(),
        (root / "dev" / ".venv").absolute(),
    }
    target = _assert_project_local_path(root, venv_path)
    if target not in expected_paths:
        raise RuntimeError(
            f"Security error: virtual environment path {target} is not an approved setup location."
        )
    _assert_project_local_path(root, python_exe)
    _assert_project_local_path(root, uv_exe)

    scripts_dir = "Scripts" if python_exe.suffix.lower() == ".exe" else "bin"
    venv_python = target / scripts_dir / f"python{python_exe.suffix}"
    cfg_path = target / "pyvenv.cfg"
    if target.is_dir() and venv_python.is_file() and cfg_path.is_file():
        try:
            result = subprocess.run(
                [str(venv_python), "-c", "import sys; print(getattr(sys, '_base_executable', sys.base_prefix))"],
                capture_output=True, text=True, timeout=10, check=False,
            )
            cfg_text = cfg_path.read_text(encoding="utf-8", errors="replace")
            cfg_home = next(
                (line.split("=", 1)[1].strip().strip('"') for line in cfg_text.splitlines() if line.strip().startswith("home =")),
                None,
            )
            if result.returncode == 0 and cfg_home:
                base_executable = Path(result.stdout.strip()).resolve()
                home_path = Path(cfg_home)
                if (
                    base_executable in {python_exe.resolve(), python_exe.parent.resolve()}
                    and home_path.is_dir()
                    and home_path.resolve() == python_exe.parent.resolve()
                ):
                    print("  Virtual environment already exists and is valid.")
                    return
        except (OSError, subprocess.SubprocessError, ValueError):
            pass

    relative_venv = target.relative_to(root)
    print(f"  Creating virtual environment at {relative_venv}...")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Re-check immediately before uv can clear or replace the target.
    _assert_project_local_path(root, target)
    result = subprocess.run(
        [str(uv_exe), "venv", "--clear", "--python", str(python_exe), str(target)],
        capture_output=True, text=True, timeout=120, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Failed to create virtual environment: {result.stderr}")
    if not venv_python.is_file() or not cfg_path.is_file():
        raise RuntimeError("Virtual environment creation returned success but required files are missing.")
    print("  Virtual environment created and validated.")


# ============================================================
# Dependency Installation
# ============================================================


def install_dependencies(
    uv_exe: Path,
    python_exe: Path,
    lock_file: Path,
    cache_dir: Path,
    project_root: Path,
) -> None:
    """Install and validate locked dependencies using project-local uv/cache paths."""
    _assert_project_local_path(project_root, uv_exe)
    _assert_project_local_path(project_root, python_exe)
    _assert_project_local_path(project_root, lock_file)
    _assert_project_local_path(project_root, cache_dir)
    if not lock_file.is_file():
        raise RuntimeError(f"Lock file not found: {lock_file}")

    cache_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["UV_CACHE_DIR"] = str(cache_dir)

    print(f"  Installing dependencies from {lock_file.name}...")
    result = subprocess.run(
        [str(uv_exe), "pip", "sync", "--python", str(python_exe), str(lock_file)],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
        env=env,
    )

    if result.returncode != 0:
        raise RuntimeError(f"Dependency installation failed: {result.stderr}")

    check = subprocess.run(
        [str(uv_exe), "pip", "check", "--python", str(python_exe)],
        capture_output=True, text=True, timeout=120, check=False, env=env,
    )
    if check.returncode != 0:
        raise RuntimeError(f"Installed dependency validation failed: {check.stdout} {check.stderr}".strip())
    print("  Dependencies installed and validated.")


# ============================================================
# Installation State
# ============================================================


@dataclass
class InstallationState:
    """Tracks installed components and their verification status."""

    schema_version: int = 1
    platform_key: str = ""
    python: dict = field(default_factory=dict)
    tools: dict = field(default_factory=dict)
    dependencies: dict = field(default_factory=dict)
    updated_at: str = ""

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "platform_key": self.platform_key,
            "python": self.python,
            "tools": self.tools,
            "dependencies": self.dependencies,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> InstallationState:
        return cls(
            schema_version=data.get("schema_version", 1),
            platform_key=data.get("platform_key", ""),
            python=data.get("python", {}),
            tools=data.get("tools", {}),
            dependencies=data.get("dependencies", {}),
            updated_at=data.get("updated_at", ""),
        )


def load_installation_state(project_root: Path) -> InstallationState:
    """Load installation state from disk."""
    state_path = project_root / "data" / "registration" / "bootstrap_state.json"
    _assert_project_local_path(project_root, state_path)
    if state_path.is_file():
        try:
            with state_path.open("r", encoding="utf-8") as f:
                return InstallationState.from_dict(json.load(f))
        except (json.JSONDecodeError, OSError):
            pass
    return InstallationState()


def save_installation_state(project_root: Path, state: InstallationState) -> None:
    """Save installation state to disk."""
    state.updated_at = datetime.now(UTC).isoformat()
    state_path = project_root / "data" / "registration" / "bootstrap_state.json"
    _assert_project_local_path(project_root, state_path)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    _assert_project_local_path(project_root, state_path)

    tmp_path = state_path.with_suffix(".json.tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(state.to_dict(), f, indent=2, ensure_ascii=False)
        f.write("\n")
    tmp_path.replace(state_path)


# ============================================================
# Main Bootstrap Logic
# ============================================================


def _check_python_version(python_exe: Path, expected_version: str, component_name: str) -> bool:
    """Check if Python executable matches expected version."""
    try:
        result = subprocess.run(
            [str(python_exe), "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if result.returncode != 0:
            print(f"  ERROR: {component_name} Python failed to execute.")
            return False
        actual_version = result.stdout.strip()
        # Extract version number (e.g., "Python 3.14.10" -> "3.14.10")
        if actual_version.lower().startswith("python "):
            actual_version = actual_version[7:]
        if actual_version != expected_version:
            print(f"  ERROR: {component_name} Python version mismatch.")
            print(f"  Expected: {expected_version}")
            print(f"  Actual:   {actual_version}")
            return False
        print(f"  {component_name} Python version {actual_version} - OK")
        return True
    except (OSError, subprocess.TimeoutExpired, subprocess.SubprocessError) as e:
        print(f"  ERROR: {component_name} Python version check failed: {e}")
        return False


def run_bootstrap(
    project_root: Path,
    platform: PlatformInfo,
    force: bool = False,
    development: bool = False,
    verbose: bool = False,
) -> int:
    """Main bootstrap orchestration."""
    print(f"\n{'=' * 60}")
    print("QuantVex Universal Bootstrap")
    print(f"Platform: {platform.platform_key}")
    print(f"Project:  {project_root}")
    print(f"{'=' * 60}\n")

    # Load installation state
    state = load_installation_state(project_root)
    state.platform_key = platform.platform_key

    # Confirm this OS/architecture has a provisionable pinned runtime before
    # validating or creating any environment directories.
    python_spec = load_runtime_manifest(project_root, platform.platform_key)
    if not python_spec:
        print(f"ERROR: No supported pinned Python runtime is defined for {platform.platform_key}.")
        print("       Setup stopped before creating or changing environment files.")
        print("       Check application/environment/manifests/runtime_manifest.json")
        return 1

    # Get expected bootstrap Python version from manifest
    deps_manifest = load_dependencies_manifest(project_root)
    expected_bootstrap_version = deps_manifest.get("python_version", "3.14.10")
    if python_spec.version != expected_bootstrap_version:
        raise RuntimeError(
            "Pinned Python version mismatch between runtime_manifest.json "
            f"({python_spec.version}) and dependencies_manifest.json "
            f"({expected_bootstrap_version})."
        )

    # Check bootstrap Python version (the one running this script)
    bootstrap_python = Path(sys.executable)
    if not _check_python_version(bootstrap_python, expected_bootstrap_version, "Bootstrap"):
        print("ERROR: Bootstrap Python version mismatch. Please re-run bootstrap.")
        return 1

    # Load installation state
    state = load_installation_state(project_root)
    state.platform_key = platform.platform_key

    # Load dependencies manifest for paths
    deps_manifest = load_dependencies_manifest(project_root)
    deps_config = deps_manifest.get("installation", {})

    # Directories (use manifest paths or defaults)
    env_root = project_root / "application" / "environment"
    python_root = env_root / "python"
    tools_root = env_root / "tools"
    downloads_dir = project_root / Path(
        deps_config.get("download_dir", "application/environment/packages/downloads")
    )
    cache_dir = project_root / Path(
        deps_config.get("cache_dir", "application/environment/packages/cache")
    )
    app_venv = env_root / ".venv"
    dev_venv = project_root / "dev" / ".venv"

    # All setup writes must remain inside the selected project tree.
    for d in [python_root, tools_root, downloads_dir, cache_dir, env_root / "temp"]:
        _assert_project_local_path(project_root, d)
        d.mkdir(parents=True, exist_ok=True)

    # Load platform-specific tools after the runtime support check above.
    tool_specs = load_tools_manifest(project_root, platform.platform_key)

    if not tool_specs:
        print(f"WARNING: No tools defined for {platform.platform_key}")

    # Filter tools by production/development
    if not development:
        tool_specs = [t for t in tool_specs if t.production]

    # Provision Python runtime
    print("\n--- Python Runtime ---")
    python_result = provision_component(project_root, python_spec, downloads_dir, force)
    state.python = {
        "version": python_spec.version,
        "path": str(python_result.install_path.relative_to(project_root)),
        "executable": str(python_result.executable_path.relative_to(project_root)),
        "verified": True,
    }

    # Provision tools
    print("\n--- Tools ---")
    for tool_spec in tool_specs:
        tool_result = provision_component(project_root, tool_spec, downloads_dir, force)
        state.tools[tool_spec.name] = {
            "version": tool_spec.version,
            "path": str(tool_result.install_path.relative_to(project_root)),
            "executable": str(tool_result.executable_path.relative_to(project_root)),
            "verified": True,
        }

    # Find uv executable (required for venv and deps)
    uv_exe = None
    for tool_name, tool_data in state.tools.items():
        if tool_name == "uv":
            uv_exe = project_root / tool_data["executable"]
            break

    if not uv_exe or not uv_exe.is_file():
        print("ERROR: uv tool not found after provisioning.")
        return 1

    # Create application virtual environment
    print("\n--- Application Environment ---")
    python_exe = project_root / state.python["executable"]
    create_virtual_environment(python_exe, app_venv, uv_exe, project_root)

    # Install application dependencies
    app_lock = (
        project_root
        / "application"
        / "environment"
        / "manifests"
        / "application-requirements.lock"
    )
    if app_lock.is_file():
        app_python = (
            app_venv
            / ("Scripts" if platform.is_windows else "bin")
            / f"python{platform.executable_suffix}"
        )
        install_dependencies(uv_exe, app_python, app_lock, cache_dir, project_root)
        state.dependencies["application"] = {
            "lock_file": str(app_lock.relative_to(project_root)),
            "installed": True,
        }
    else:
        raise RuntimeError(
            "Mandatory application lock file not found: "
            f"{app_lock}. Setup cannot continue."
        )

    # Development environment
    if development and (project_root / "dev").is_dir():
        print("\n--- Development Environment ---")
        create_virtual_environment(python_exe, dev_venv, uv_exe, project_root)

        dev_lock = project_root / "dev" / "requirements-dev.lock"
        if dev_lock.is_file():
            dev_python = (
                dev_venv
                / ("Scripts" if platform.is_windows else "bin")
                / f"python{platform.executable_suffix}"
            )
            install_dependencies(uv_exe, dev_python, dev_lock, cache_dir, project_root)
            state.dependencies["development"] = {
                "lock_file": str(dev_lock.relative_to(project_root)),
                "installed": True,
            }
        else:
            print("  WARNING: Development lock file not found.")

    # Final verification
    print("\n--- Verification ---")
    verify_ok = True

    # Verify Python
    python_exe = project_root / state.python["executable"]
    try:
        result = subprocess.run(
            [str(python_exe), "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        actual_python = (result.stdout or result.stderr).strip()
        if result.returncode == 0 and actual_python == f"Python {python_spec.version}":
            print(f"  Python: {actual_python} - OK")
        else:
            print(f"  Python: FAILED (expected Python {python_spec.version}; got {actual_python or 'no version output'})")
            verify_ok = False
    except (OSError, subprocess.TimeoutExpired, subprocess.SubprocessError) as e:
        print(f"  Python: ERROR - {e}")
        verify_ok = False

    # Verify uv
    try:
        result = subprocess.run(
            [str(uv_exe), "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        expected_uv = next((item.expected_version_output for item in tool_specs if item.name == "uv"), "")
        actual_uv = (result.stdout or result.stderr).strip()
        if result.returncode == 0 and (not expected_uv or expected_uv in actual_uv):
            print(f"  uv: {actual_uv} - OK")
        else:
            print(f"  uv: FAILED (expected {expected_uv or 'a successful version check'}; got {actual_uv or 'no version output'})")
            verify_ok = False
    except (OSError, subprocess.TimeoutExpired, subprocess.SubprocessError) as e:
        print(f"  uv: ERROR - {e}")
        verify_ok = False

    # Verify application venv
    app_python = (
        app_venv
        / ("Scripts" if platform.is_windows else "bin")
        / f"python{platform.executable_suffix}"
    )
    if app_python.is_file():
        try:
            result = subprocess.run(
                [str(app_python), "-c", "import sys; print(sys.version.split()[0])"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if result.returncode == 0:
                print(f"  App venv: Python {result.stdout.strip()} - OK")
            else:
                print("  App venv: FAILED")
                verify_ok = False
        except (OSError, subprocess.TimeoutExpired, subprocess.SubprocessError) as e:
            print(f"  App venv: ERROR - {e}")
            verify_ok = False
    else:
        print("  App venv: MISSING")
        verify_ok = False

    print(f"\n{'=' * 60}")
    if verify_ok:
        save_installation_state(project_root, state)
        print("SUCCESS: QuantVex bootstrap completed successfully!")
        print(f"{'=' * 60}\n")
        print("Next steps:")
        print("  Windows:     quantvex status")
        print("  Linux/macOS: Not yet supported")
        print("  Then:        quantvex start")
        return 0
    else:
        print("FAILURE: Some verification checks failed.")
        print(f"{'=' * 60}\n")
        return 1


# ============================================================
# Entry Point
# ============================================================


def main() -> int:
    parser = argparse.ArgumentParser(
        description="QuantVex Universal Bootstrap",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python bootstrap.py                    # Normal bootstrap
  python bootstrap.py --force            # Force re-download and reinstall
  python bootstrap.py --development      # Include development tools
  python bootstrap.py --verbose          # Verbose output
        """,
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force re-download and reinstall all components",
    )
    parser.add_argument(
        "--development",
        action="store_true",
        help="Include development tools and environment",
    )
    parser.add_argument("--verbose", action="store_true", help="Verbose output")
    parser.add_argument(
        "--project-root",
        type=Path,
        help="Project root directory (auto-detected if omitted)",
    )

    args = parser.parse_args()

    # Detect platform
    platform = detect_platform()

    # Find project root
    if args.project_root:
        project_root = args.project_root.resolve()
    else:
        # When run from wrapper, QUANTVEX_PROJECT_ROOT is set
        env_root = os.environ.get("QUANTVEX_PROJECT_ROOT")
        if env_root:
            project_root = Path(env_root).resolve()
        else:
            project_root = find_project_root(Path.cwd())

    # Verify project structure
    if (
        not (project_root / "README.md").is_file()
        or not (project_root / "application" / "control_center" / "cli.py").is_file()
    ):
        print(f"ERROR: Not a valid QuantVex project: {project_root}")
        return 1

    # Run bootstrap
    try:
        return run_bootstrap(
            project_root=project_root,
            platform=platform,
            force=args.force,
            development=args.development,
            verbose=args.verbose,
        )
    except KeyboardInterrupt:
        print("\n\nBootstrap interrupted by user.")
        return 130
    except (OSError, RuntimeError, subprocess.SubprocessError) as e:
        print(f"\nERROR: {e}")
        if args.verbose:
            import traceback

            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())