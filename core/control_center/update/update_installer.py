"""Apply a staged Main source snapshot without a pre-update backup.

This is a deliberately temporary installer mode. It preserves Git metadata,
user data, developer files, and locally modified tracked files. It cannot roll
back files already replaced if the process or machine stops mid-install.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .main_download_manager import DownloadedMain

PROTECTED_TOP_LEVEL = {".git", "dev", "data"}
PROTECTED_ENV_PATHS = {
    "essentials/runtime/environment/.venv",
    "essentials/runtime/python",
    "essentials/runtime/tools",
    "essentials/runtime/packages/cache",
    "essentials/runtime/packages/python-cache",
    "essentials/runtime/state",
    "essentials/runtime/temp",
    "essentials/runtime/xdg",
}
MAX_SYNC_OUTPUT = 4000


class UpdateInstallError(RuntimeError):
    """Raised when a staged update cannot be safely applied or verified."""


@dataclass(frozen=True)
class InstallResult:
    commit: str
    installed_files: int
    preserved_local_files: tuple[str, ...]
    python_version: str
    uv_version: str
    package_sync_performed: bool


def _relative(path: Path, root: Path) -> str:
    value = path.relative_to(root).as_posix()
    if not value or value.startswith("../"):
        raise UpdateInstallError("The update contains a path outside the project root.")
    return value


def _local_changes(root: Path) -> set[str]:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "-z", "--untracked-files=all"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=15, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise UpdateInstallError("Could not inspect local developer changes; refusing to install.") from exc
    if result.returncode != 0:
        raise UpdateInstallError("Could not inspect local developer changes; refusing to install.")
    changed: set[str] = set()
    for record in result.stdout.split("\0"):
        if not record:
            continue
        path_text = record[3:] if len(record) >= 4 else ""
        if path_text:
            changed.add(path_text.replace("\\", "/"))
    return changed


def _is_protected(relative: str) -> bool:
    normalized = relative.strip("/").replace("\\", "/")
    first = normalized.split("/", 1)[0].casefold()
    if first in PROTECTED_TOP_LEVEL:
        return True
    folded = normalized.casefold()
    return any(folded == item or folded.startswith(item + "/") for item in PROTECTED_ENV_PATHS)


def _read_json(path: Path, label: str) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateInstallError(f"The staged {label} is missing or invalid.") from exc
    if not isinstance(value, dict):
        raise UpdateInstallError(f"The staged {label} must contain a JSON object.")
    return value


def _validate_pins(source: Path, root: Path) -> tuple[str, str, Path]:
    manifest_path = source / "essentials/runtime/manifests/bootstrap_manifest.json"
    manifest = _read_json(manifest_path, "environment manifest")
    python_version = manifest.get("python_version")
    uv_version = manifest.get("uv_version")
    lock_relative = manifest.get("dependency_lock")
    if not isinstance(python_version, str) or not python_version or not isinstance(uv_version, str) or not uv_version:
        raise UpdateInstallError("The staged environment manifest does not define pinned Python and uv versions.")
    if not isinstance(lock_relative, str) or not lock_relative or ".." in Path(lock_relative).parts or Path(lock_relative).is_absolute():
        raise UpdateInstallError("The staged environment manifest contains an unsafe dependency lock path.")
    lock = source / "essentials/runtime" / lock_relative
    if not lock.is_file():
        raise UpdateInstallError("The staged dependency lockfile is missing.")
    lines = [line.strip() for line in lock.read_text(encoding="utf-8-sig").splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if not lines or any("==" not in line for line in lines):
        raise UpdateInstallError("The staged dependency lockfile contains an unpinned or unsupported requirement.")

    current_python = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if current_python != python_version:
        raise UpdateInstallError(
            f"This update pins Python {python_version}, but the running updater uses {current_python}. "
            "Pinned Python runtime replacement is not yet implemented; no project files were changed."
        )
    env = root / "essentials/runtime"
    scripts = "Scripts" if platform.system().casefold() == "windows" else "bin"
    uv_name = "uv.exe" if platform.system().casefold() == "windows" else "uv"
    python_name = "python.exe" if platform.system().casefold() == "windows" else "python"
    uv = env / "tools/uv" / uv_name
    venv_python = env / "environment" / ".venv" / scripts / python_name
    if not uv.is_file() or not venv_python.is_file():
        raise UpdateInstallError("The project-local Python environment or uv tool is missing; run QuantVex setup first.")
    try:
        uv_probe = subprocess.run([str(uv), "--version"], capture_output=True, text=True, timeout=10, check=False)
        py_probe = subprocess.run([str(venv_python), "-B", "-c", "import platform; print(platform.python_version())"], capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise UpdateInstallError("Could not verify the installed project-local runtime.") from exc
    if uv_probe.returncode != 0 or uv_probe.stdout.strip() != f"uv {uv_version}":
        raise UpdateInstallError(f"Installed uv does not match the staged pinned version {uv_version}.")
    if py_probe.returncode != 0 or py_probe.stdout.strip() != python_version:
        raise UpdateInstallError(f"Installed project Python does not match the staged pinned version {python_version}.")
    return python_version, uv_version, lock


def install_main_update(
    download: DownloadedMain,
    project_root: Path,
    *,
    progress: Callable[[str], None] | None = None,
) -> InstallResult:
    """Install a verified Main snapshot, temporarily bypassing backup creation."""
    try:
        root = Path(project_root).resolve(strict=True)
        source = download.source_directory.resolve(strict=True)
    except OSError as exc:
        raise UpdateInstallError("The project root or staged Main source cannot be resolved.") from exc
    if not root.is_dir() or not source.is_dir() or not source.is_relative_to(root / "essentials/runtime/temp/update/main"):
        raise UpdateInstallError("The staged Main source is not inside the expected project-local staging area.")
    if not (source / "core/control_center/core/cli/main.py").is_file():
        raise UpdateInstallError("The staged Main snapshot is missing the QuantVex application entry point.")

    staged_hashes: dict[str, str] = {}
    for candidate in source.rglob("*"):
        if candidate.is_symlink():
            raise UpdateInstallError("The staged source contains a symbolic link; refusing installation.")
        if candidate.is_file():
            relative = _relative(candidate, source)
            digest = hashlib.sha256()
            with candidate.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            staged_hashes[relative] = digest.hexdigest()
    if staged_hashes != download.file_hashes:
        raise UpdateInstallError("The staged Main source changed after download verification; refusing installation.")

    python_version, uv_version, lock_source = _validate_pins(source, root)
    from .revision_state import RevisionStateError, load_revision_state, local_changes

    try:
        revision_state = load_revision_state(root)
        changed = local_changes(root, revision_state)
    except RevisionStateError as exc:
        raise UpdateInstallError(str(exc)) from exc
    critical_paths = {
        "essentials/runtime/manifests/bootstrap_manifest.json",
        "essentials/runtime/manifests/application-requirements.lock",
        "core/control_center/app/version.json",
    }
    critical_changes = sorted(changed & critical_paths)
    if critical_changes:
        raise UpdateInstallError(
            "A locally modified update manifest, dependency lockfile, or version file must be reviewed before updating: "
            + ", ".join(critical_changes)
            + ". No project files were changed."
        )
    # Modified files are retained rather than overwritten. The snapshot itself is
    # downloaded separately, so the user's existing worktree remains available.
    preserved: list[str] = []
    install_plan: list[tuple[Path, Path, str]] = []
    for candidate in source.rglob("*"):
        if candidate.is_symlink():
            raise UpdateInstallError("The staged source contains a symbolic link; refusing installation.")
        if not candidate.is_file():
            continue
        relative = _relative(candidate, source)
        if _is_protected(relative):
            continue
        destination = root / Path(*relative.split("/"))
        if relative in changed or (
            destination.exists()
            and revision_state is not None
            and relative not in revision_state["files"]
        ):
            preserved.append(relative)
            continue
        try:
            destination.resolve(strict=False).relative_to(root)
        except ValueError as exc:
            raise UpdateInstallError(f"The destination for {relative} resolves outside the project root.") from exc
        install_plan.append((candidate, destination, relative))

    if not install_plan:
        raise UpdateInstallError("The Main snapshot contains no eligible files to install.")

    # Stage every replacement beside its destination before the first replacement.
    prepared: list[tuple[Path, Path, str]] = []
    try:
        for candidate, destination, relative in install_plan:
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_name(destination.name + f".qv-update-{download.commit[:12]}.tmp")
            if temporary.exists():
                temporary.unlink()
            shutil.copy2(candidate, temporary)
            source_hash = hashlib.sha256(candidate.read_bytes()).digest()
            staged_hash = hashlib.sha256(temporary.read_bytes()).digest()
            if source_hash != staged_hash:
                raise UpdateInstallError(f"Staged copy verification failed for {relative}.")
            prepared.append((temporary, destination, relative))
        if progress:
            progress("Applying the staged update files...")
        for temporary, destination, relative in prepared:
            os.replace(temporary, destination)
    except (OSError, UpdateInstallError) as exc:
        for temporary, _, _ in prepared:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
        if isinstance(exc, UpdateInstallError):
            raise
        raise UpdateInstallError("The update could not be fully applied. Backup/rollback is not enabled in this temporary mode.") from exc

    # Sync dependencies only after the new source and lockfile are in place.
    env = root / "essentials/runtime"
    scripts = "Scripts" if platform.system().casefold() == "windows" else "bin"
    uv_name = "uv.exe" if platform.system().casefold() == "windows" else "uv"
    python_name = "python.exe" if platform.system().casefold() == "windows" else "python"
    uv = env / "tools/uv" / uv_name
    venv_python = env / "environment" / ".venv" / scripts / python_name
    manifest = _read_json(source / "essentials/runtime/manifests/bootstrap_manifest.json", "environment manifest")
    lock_target = env / manifest["dependency_lock"]
    if not lock_target.is_file():
        raise UpdateInstallError("The updated dependency lockfile was not installed at its declared location.")
    if progress:
        progress("Synchronizing the pinned project dependencies...")
    sync = subprocess.run(
        [str(uv), "pip", "sync", "--python", str(venv_python), str(lock_target)],
        cwd=root, capture_output=True, text=True, timeout=600, check=False,
    )
    if sync.returncode != 0:
        detail = (sync.stderr or sync.stdout).strip()[-MAX_SYNC_OUTPUT:]
        raise UpdateInstallError(
            "Source files were updated, but pinned package synchronization failed. "
            "Backup/rollback is not enabled in this temporary mode. " + detail
        )

    version_file = root / "core/control_center/app/version.json"
    version_info = _read_json(version_file, "installed version metadata")
    if version_info.get("product") != "QuantVex":
        raise UpdateInstallError("Post-update verification failed: product metadata is invalid.")
    return InstallResult(
        commit=download.commit,
        installed_files=len(prepared),
        preserved_local_files=tuple(sorted(preserved)),
        python_version=python_version,
        uv_version=uv_version,
        package_sync_performed=True,
    )
