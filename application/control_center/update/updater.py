"""GitHub-based release and development update workflows."""

from __future__ import annotations

import ast
import fnmatch
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

REPOSITORY = "veriklarnexus/QuantVex"
API_ROOT = f"https://api.github.com/repos/{REPOSITORY}"
MANIFEST_PATH = "application/environment/manifests/update_manifest.json"
USER_AGENT = "QuantVex-Updater"
MAX_ARCHIVE_BYTES = 4 * 1024 * 1024 * 1024


class UpdateError(RuntimeError):
    """Raised when an update cannot be completed safely."""


def _request_json(url: str, *, timeout: int = 45) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError(
                "No official QuantVex release is published yet."
                if url.endswith("/releases/latest")
                else "GitHub could not find the requested update source (HTTP 404)."
            ) from exc
        raise UpdateError(f"GitHub request failed (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise UpdateError(f"Could not contact GitHub: {exc}") from exc
    if not isinstance(payload, dict):
        raise UpdateError("GitHub returned an unexpected response.")
    return payload


def resolve_source(*, development: bool) -> tuple[str, str, str]:
    """Return source channel, immutable commit SHA and display version."""
    if development:
        branch = _request_json(f"{API_ROOT}/branches/main")
        commit = branch.get("commit", {}).get("sha")
        if not isinstance(commit, str) or len(commit) != 40:
            raise UpdateError("GitHub did not provide a valid main-branch commit.")
        return "main", commit, commit[:12]

    release = _request_json(f"{API_ROOT}/releases/latest")
    tag = release.get("tag_name")
    if not isinstance(tag, str) or not tag:
        raise UpdateError("The latest GitHub Release has no valid tag.")
    commit_data = _request_json(f"{API_ROOT}/commits/{tag}")
    commit = commit_data.get("sha")
    if not isinstance(commit, str) or len(commit) != 40:
        raise UpdateError("The release tag could not be resolved to a commit.")
    return "release", commit, tag


def _download_archive(commit: str, destination: Path) -> None:
    url = f"{API_ROOT}/zipball/{commit}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            total = 0
            with destination.open("wb") as output:
                while chunk := response.read(1024 * 1024):
                    total += len(chunk)
                    if total > MAX_ARCHIVE_BYTES:
                        raise UpdateError(
                            "The update archive exceeds the safety limit."
                        )
                    output.write(chunk)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        destination.unlink(missing_ok=True)
        raise UpdateError(f"Could not download the QuantVex update: {exc}") from exc


def _safe_archive_members(
    archive: zipfile.ZipFile,
) -> tuple[str, list[zipfile.ZipInfo]]:
    members = archive.infolist()
    roots = set()
    for member in members:
        path = PurePosixPath(member.filename)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise UpdateError("The update archive contains an unsafe file path.")
        if ":" in path.parts[0] or path.parts[0] in {".", ".."}:
            raise UpdateError("The update archive contains an invalid root path.")
        roots.add(path.parts[0])
        mode = member.external_attr >> 16
        if mode & 0o170000 == 0o120000:
            raise UpdateError("The update archive contains a symbolic link.")
    if len(roots) != 1:
        raise UpdateError("The update archive has an unexpected directory layout.")
    return next(iter(roots)), members


def _is_excluded(relative: str, patterns: list[str]) -> bool:
    path = relative.replace("\\", "/").strip("/")
    parts = path.split("/")
    if parts and parts[0].casefold() in {"data", ".git"}:
        return True
    for pattern in patterns:
        normalized = pattern.replace("\\", "/").strip("/")
        candidates = ["/".join(parts[:index]) for index in range(1, len(parts) + 1)]
        if any(
            fnmatch.fnmatchcase(candidate.casefold(), normalized.casefold())
            for candidate in candidates
        ):
            return True
        if fnmatch.fnmatchcase(path.casefold(), normalized.casefold()):
            return True
    return False


def _is_managed(relative: str, roots: list[str], exclusions: list[str]) -> bool:
    path = relative.replace("\\", "/").strip("/")
    if _is_excluded(path, exclusions):
        return False
    for root in roots:
        normalized = root.replace("\\", "/").strip("/")
        if path == normalized or path.startswith(normalized.rstrip("/") + "/"):
            return True
    return False


def _iter_project_files(root: Path, roots: list[str], exclusions: list[str]):
    """Walk only managed roots and prune excluded directories before descent."""
    for item in roots:
        base = root / Path(*PurePosixPath(item).parts)
        if base.is_symlink() or not base.resolve().is_relative_to(root.resolve()):
            raise UpdateError(f"Managed update root is unsafe: {item}")
        if base.is_file():
            relative = base.relative_to(root).as_posix()
            if not _is_excluded(relative, exclusions):
                yield base
            continue
        if not base.is_dir():
            continue
        for current, directories, filenames in os.walk(base):
            current_path = Path(current)
            relative_dir = current_path.relative_to(root).as_posix()
            directories[:] = [
                name
                for name in directories
                if not _is_excluded(f"{relative_dir}/{name}", exclusions)
            ]
            for filename in filenames:
                candidate = current_path / filename
                relative = candidate.relative_to(root).as_posix()
                if (
                    not _is_excluded(relative, exclusions)
                    and not candidate.is_symlink()
                ):
                    yield candidate


def _iter_backup_files(root: Path, exclusions: list[str]):
    """Walk the project for backup while pruning protected and transient trees."""
    for current, directories, filenames in os.walk(root):
        current_path = Path(current)
        relative_dir = current_path.relative_to(root).as_posix()
        if relative_dir == ".":
            relative_dir = ""
        directories[:] = [
            name
            for name in directories
            if not _is_excluded(f"{relative_dir}/{name}".strip("/"), exclusions)
        ]
        for filename in filenames:
            candidate = current_path / filename
            relative = candidate.relative_to(root).as_posix()
            if not _is_excluded(relative, exclusions) and not candidate.is_symlink():
                yield candidate


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_blob_sha1(path: Path) -> str:
    content = path.read_bytes()
    header = f"blob {len(content)}\0".encode("ascii")
    return hashlib.sha1(header + content).hexdigest()


def _python_symbols(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, SyntaxError):
        return []
    symbols = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbols.append(node.name)
    return sorted(set(symbols))


def _validate_policy_paths(roots: list[str], exclusions: list[str]) -> None:
    """Reject absolute/traversal paths and forbid protected roots as managed roots."""
    for value in [*roots, *exclusions]:
        normalized = value.replace("\\", "/")
        candidate = PurePosixPath(normalized)
        if (
            not normalized
            or not candidate.parts
            or candidate.is_absolute()
            or ".." in candidate.parts
            or ":" in normalized
        ):
            raise UpdateError("The update manifest contains an unsafe path rule.")
    for value in roots:
        first = PurePosixPath(value.replace("\\", "/")).parts[0].casefold()
        if first in {"data", ".git"}:
            raise UpdateError("The update manifest cannot manage Data/ or .git/.")


def _resolve_manifest_path(root: Path, relative: str) -> Path:
    """Resolve a manifest path without allowing escape into protected storage."""
    normalized = relative.replace("\\", "/")
    candidate = PurePosixPath(normalized)
    if (
        not normalized
        or not candidate.parts
        or candidate.is_absolute()
        or ".." in candidate.parts
        or ":" in normalized
        or candidate.parts[0].casefold() in {"data", ".git"}
    ):
        raise UpdateError("The update manifest references an unsafe path.")
    target = root.joinpath(*candidate.parts)
    if not target.resolve().is_relative_to(root.resolve()):
        raise UpdateError("The update manifest references a path outside QuantVex.")
    return target


def build_release_manifest(
    extracted_root: Path,
    policy: dict[str, Any],
    *,
    channel: str,
    commit: str,
    version: str,
    trusted_tree: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Inventory release files, directories, hashes, symbols and configurations."""
    roots = policy.get("managed_roots")
    exclusions = policy.get("exclude_paths")
    if (
        not isinstance(roots, list)
        or not roots
        or not all(isinstance(item, str) for item in roots)
    ):
        raise UpdateError("The update manifest has no valid managed_roots list.")
    if not isinstance(exclusions, list) or not all(
        isinstance(item, str) for item in exclusions
    ):
        raise UpdateError("The update manifest has invalid exclusion rules.")
    _validate_policy_paths(roots, exclusions)
    exclusions = list(
        dict.fromkeys(["data", ".git", "application/environment/temp", *exclusions])
    )

    files = []
    directories = set()
    functions = {}
    configurations = []
    for path in sorted(extracted_root.rglob("*")):
        relative = path.relative_to(extracted_root).as_posix()
        if not _is_managed(relative, roots, exclusions):
            continue
        if path.is_symlink():
            raise UpdateError(f"Symbolic links are not permitted: {relative}")
        if path.is_dir():
            directories.add(relative)
            continue
        if not path.is_file():
            continue
        if trusted_tree is not None:
            expected_blob = trusted_tree.get(relative)
            if expected_blob is None or _git_blob_sha1(path) != expected_blob:
                raise UpdateError(f"GitHub source integrity check failed: {relative}")
        entry = {"path": relative, "sha256": _sha256(path), "size": path.stat().st_size}
        files.append(entry)
        suffix = path.suffix.casefold()
        if suffix in {".json", ".toml", ".yaml", ".yml", ".ini", ".cfg", ".lock"}:
            configurations.append(relative)
        if suffix == ".py":
            symbols = _python_symbols(path)
            if symbols:
                functions[relative] = symbols
        parent = PurePosixPath(relative).parent
        while str(parent) not in {".", ""}:
            directories.add(parent.as_posix())
            parent = parent.parent

    if trusted_tree is not None:
        expected_paths = {
            path for path in trusted_tree if _is_managed(path, roots, exclusions)
        }
        actual_paths = {item["path"] for item in files}
        if expected_paths != actual_paths:
            raise UpdateError(
                "The downloaded archive does not match the GitHub commit tree."
            )

    return {
        "schema_version": 1,
        "channel": channel,
        "version": version,
        "release_version": policy.get("release_version"),
        "commit": commit,
        "generated_at": datetime.now(UTC).isoformat(),
        "managed_roots": roots,
        "exclude_paths": exclusions,
        "files": files,
        "directories": sorted(directories),
        "functions_and_classes": functions,
        "configuration_files": sorted(configurations),
        "runtime": policy.get("runtime", {}),
        "dependencies": policy.get("dependencies", {}),
        "tools": policy.get("tools", {}),
    }


def create_backup(root: Path, data_root: Path) -> Path:
    """Create and fully verify a pre-update backup under Data/backup."""
    root = root.resolve()
    if data_root.is_symlink() or not data_root.resolve().is_relative_to(root):
        raise UpdateError("The Data directory must remain inside the QuantVex project.")
    backup_dir = data_root / "backup"
    backup_dir.mkdir(parents=True, exist_ok=True)

    # Identify the exact pre-update state being protected. Prefer the actual
    # checkout commit; use the persisted updater record for non-Git installs.
    commit = _local_git_commit(root)
    if not commit:
        try:
            from installation.manifest import read_manifest

            saved_installation = read_manifest(
                {"registration": data_root / "registration"}
            ).get("installation", {})
            commit = saved_installation.get("commit_id")
        except (RuntimeError, OSError):
            commit = None
    if not commit:
        commit = _read_update_state(data_root).get("installed_commit")
    commit_id = (
        "".join(
            character for character in commit.lower() if character in "0123456789abcdef"
        )[:12]
        if isinstance(commit, str)
        else ""
    ) or "unknown"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    unique_id = uuid.uuid4().hex[:8]
    backup_path = backup_dir / (f"pre_update_{commit_id}_{stamp}_{unique_id}.zip")
    excluded = [
        "data",
        ".git",
        "**/.venv",
        "dev/tmp",
        "dev/tools",
        "**/__pycache__",
        "**/.pytest_cache",
        "**/.ruff_cache",
        "application/environment/temp",
        "application/environment/packages/cache",
        "application/environment/packages/downloads",
        "*.pyc",
        "*.pyo",
    ]
    source_files = list(_iter_backup_files(root, excluded))
    expected = {
        path.relative_to(root).as_posix(): (path.stat().st_size, _sha256(path))
        for path in source_files
    }
    try:
        with zipfile.ZipFile(
            backup_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3
        ) as archive:
            for path in source_files:
                archive.write(path, path.relative_to(root).as_posix())

        if not backup_path.is_file() or backup_path.stat().st_size == 0:
            raise UpdateError("Pre-update backup could not be verified.")

        with zipfile.ZipFile(backup_path) as archive:
            if archive.testzip() is not None:
                raise UpdateError("Pre-update backup verification failed.")
            entries = {item.filename: item for item in archive.infolist()}
            if set(entries) != set(expected):
                raise UpdateError("Pre-update backup is incomplete.")
            for relative, (size, digest) in expected.items():
                item = entries[relative]
                if item.file_size != size:
                    raise UpdateError("Pre-update backup verification failed.")
                content_hash = hashlib.sha256()
                with archive.open(item) as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        content_hash.update(chunk)
                if content_hash.hexdigest() != digest:
                    raise UpdateError("Pre-update backup verification failed.")
    except (OSError, zipfile.BadZipFile) as exc:
        backup_path.unlink(missing_ok=True)
        raise UpdateError(f"Pre-update backup failed: {exc}") from exc
    except UpdateError:
        backup_path.unlink(missing_ok=True)
        raise
    return backup_path


def _restore_backup(
    backup: Path, root: Path, roots: list[str], exclusions: list[str]
) -> None:
    """Best-effort restoration of release-managed files after an apply failure."""
    with zipfile.ZipFile(backup) as archive:
        preserved = set(archive.namelist())
        for path in _iter_project_files(root, roots, exclusions):
            relative = path.relative_to(root).as_posix()
            if relative not in preserved:
                path.unlink(missing_ok=True)
        for member in archive.infolist():
            relative = PurePosixPath(member.filename)
            if relative.is_absolute() or ".." in relative.parts:
                continue
            if _is_excluded(relative.as_posix(), exclusions):
                continue
            target = root.joinpath(*relative.parts)
            if not target.resolve().is_relative_to(root.resolve()):
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)


def _apply_archive(
    extracted_root: Path,
    root: Path,
    manifest: dict[str, Any],
) -> None:
    roots = manifest["managed_roots"]
    exclusions = manifest["exclude_paths"]
    target_files = {
        item["path"]: extracted_root / Path(*PurePosixPath(item["path"]).parts)
        for item in manifest["files"]
    }
    hashes = {item["path"]: item["sha256"] for item in manifest["files"]}
    for relative, source in target_files.items():
        if _is_excluded(relative, exclusions):
            raise UpdateError(
                f"Manifest attempted to include protected path: {relative}"
            )
        if _sha256(source) != hashes.get(relative):
            raise UpdateError(f"Update file integrity check failed: {relative}")

    current_files = [
        (path.relative_to(root).as_posix(), path)
        for path in _iter_project_files(root, roots, exclusions)
    ]

    for relative, path in current_files:
        if relative not in target_files:
            path.unlink()

    target_directories = set(manifest.get("directories", []))
    for directory in target_directories:
        target = root / Path(*PurePosixPath(directory).parts)
        if not target.resolve().is_relative_to(root.resolve()):
            raise UpdateError(f"Update directory escapes the project root: {directory}")
        target.mkdir(parents=True, exist_ok=True)

    managed_directories = []
    for managed_root in roots:
        base = root / Path(*PurePosixPath(managed_root).parts)
        if base.is_dir():
            for current, directories, _filenames in os.walk(base):
                current_path = Path(current)
                relative_dir = current_path.relative_to(root).as_posix()
                directories[:] = [
                    name
                    for name in directories
                    if not _is_excluded(f"{relative_dir}/{name}", exclusions)
                ]
                managed_directories.append((relative_dir, current_path))
    for relative_dir, directory_path in sorted(
        managed_directories, key=lambda item: item[0].count("/"), reverse=True
    ):
        if relative_dir not in target_directories and not any(directory_path.iterdir()):
            directory_path.rmdir()

    for relative, source in target_files.items():
        target = root / Path(*PurePosixPath(relative).parts)
        if not target.resolve().is_relative_to(root.resolve()):
            raise UpdateError(f"Update path escapes the project root: {relative}")
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".qv-update-tmp")
        shutil.copy2(source, temporary)
        os.replace(temporary, target)


def manifest_hash(manifest: dict[str, Any], relative: str) -> str:
    for item in manifest["files"]:
        if item["path"] == relative:
            return item["sha256"]
    raise UpdateError(f"Manifest is missing the hash for {relative}.")


def _ensure_venv_runtime(
    uv: Path, environment: Path, base_python: Path, root: Path
) -> None:
    """Recreate an isolated environment when its base Python changed or is missing."""
    venv_python = _venv_python(environment)
    if venv_python.is_file():
        try:
            result = _run(
                [
                    str(venv_python),
                    "-c",
                    "import sys; print(getattr(sys, "
                    "'_base_executable', sys.base_prefix))",
                ],
                cwd=root,
            )
        except OSError:
            result = None
        if result is not None and result.returncode == 0:
            try:
                reported_base = Path(result.stdout.strip()).resolve()
                if reported_base in {
                    base_python.resolve(),
                    base_python.parent.resolve(),
                }:
                    return
            except OSError:
                pass

    result = _run(
        [
            str(uv),
            "venv",
            "--clear",
            "--python",
            str(base_python),
            str(environment),
        ],
        cwd=root,
    )
    if result.returncode or not venv_python.is_file():
        detail = (result.stderr or result.stdout).strip()
        raise UpdateError(
            f"Could not prepare the managed Python environment: {detail[-1000:]}"
        )


def _reconcile_dependencies(
    root: Path, manifest: dict[str, Any], *, development: bool = False
) -> None:
    dependencies = manifest.get("dependencies", {})
    uv_relative = manifest.get("tools", {}).get("uv_path")
    if not uv_relative:
        raise UpdateError("The update manifest does not define the uv tool path.")
    uv = _resolve_manifest_path(root, uv_relative)
    if not uv.is_file():
        raise UpdateError("The required uv tool is missing after the file update.")

    expected_uv = manifest.get("tools", {}).get("uv_version")
    if expected_uv:
        result = _run([str(uv), "--version"], cwd=root)
        if result.returncode or result.stdout.strip() != expected_uv:
            raise UpdateError(
                "The installed uv version does not match the release manifest."
            )

    runtime = manifest.get("runtime", {})
    python_relative = runtime.get("python_path")
    expected_python = runtime.get("python_version")
    base_python = None
    if python_relative and expected_python:
        executable_name = "python.exe" if os.name == "nt" else "python3"
        base_python = _resolve_manifest_path(root, python_relative) / executable_name
        if not base_python.is_file():
            raise UpdateError("The Python runtime required by this release is missing.")
        result = _run(
            [str(base_python), "-c", "import sys; print(sys.version.split()[0])"],
            cwd=root,
        )
        if result.returncode or result.stdout.strip() != expected_python:
            raise UpdateError(
                "The Python runtime version does not match the release manifest."
            )

    app_lock = dependencies.get("application_lock")
    if app_lock:
        if base_python is None:
            raise UpdateError(
                "The release manifest does not define its Python runtime."
            )
        app_environment = root / "application" / "environment" / ".venv"
        _ensure_venv_runtime(uv, app_environment, base_python, root)
        _sync_lock(
            uv,
            _venv_python(app_environment),
            _resolve_manifest_path(root, app_lock),
            root,
        )

    dev_lock = dependencies.get("development_lock")
    dev_dir = root / "dev"
    if development and dev_lock and dev_dir.is_dir():
        if base_python is None:
            raise UpdateError(
                "The release manifest does not define its Python runtime."
            )
        dev_environment = dev_dir / ".venv"
        _ensure_venv_runtime(uv, dev_environment, base_python, root)
        _sync_lock(
            uv,
            _venv_python(dev_environment),
            _resolve_manifest_path(root, dev_lock),
            root,
        )


def _venv_python(environment: Path) -> Path:
    if os.name == "nt":
        return environment / "Scripts" / "python.exe"
    return environment / "bin" / "python"


def _run(command: list[str], *, cwd: Path) -> Any:
    import subprocess

    return subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _sync_lock(uv: Path, python: Path, lock: Path, root: Path) -> None:
    if not lock.is_file():
        raise UpdateError(f"A release dependency lock is missing: {lock.name}")
    if not python.is_file():
        raise UpdateError(f"A managed Python environment is missing: {python}")
    result = _run(
        [str(uv), "pip", "sync", "--python", str(python), str(lock)], cwd=root
    )
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise UpdateError(f"Dependency reconciliation failed: {detail[-1200:]}")


def _update_state_path(data_root: Path) -> Path:
    return data_root / "update" / "update_state.json"


def _read_update_state(data_root: Path) -> dict[str, Any]:
    state_path = _update_state_path(data_root)
    if not state_path.is_file():
        return {}
    try:
        value = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _write_update_state(
    data_root: Path,
    *,
    channel: str,
    version: str,
    commit: str,
) -> None:
    state_path = _update_state_path(data_root)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state = _read_update_state(data_root)
    if channel == "release":
        state["last_release_tag"] = version
    state.update(
        {
            "schema_version": 1,
            "installed_channel": channel,
            "installed_version": version,
            "installed_commit": commit,
            "updated_at": datetime.now(UTC).isoformat(),
        }
    )
    temporary = state_path.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, state_path)


def _local_git_commit(root: Path) -> str | None:
    """Return the checked-out commit for a Git working tree, when available."""
    git_metadata = root / ".git"
    if not git_metadata.exists():
        return None
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    commit = result.stdout.strip().lower()
    if result.returncode != 0 or len(commit) != 40:
        return None
    return commit


def report_available_release(layout: dict[str, Path]) -> None:
    """Show a release notice in `quantvex status` only when one is available.

    Network errors, missing releases and unreadable local metadata are silent:
    status remains a local readiness report and never becomes an error screen.
    This function only reads release metadata; it never downloads or installs.
    """
    try:
        root = layout["root"].resolve()
        data_root = layout["data_root"]
        if data_root.is_symlink() or not data_root.resolve().is_relative_to(root):
            return
        policy_path = layout["environment"] / "manifests" / "update_manifest.json"
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
        state = _read_update_state(data_root)
        installed = state.get("last_release_tag") or policy.get("release_version")
        if not isinstance(installed, str) or not installed:
            return
        release = _request_json(f"{API_ROOT}/releases/latest", timeout=5)
        latest = release.get("tag_name")
        if not isinstance(latest, str) or not latest or latest == installed:
            return
    except (OSError, UpdateError, TypeError, ValueError):
        return

    experience = _experience()
    lines = [
        "^  NEW QUANTVEX RELEASE AVAILABLE",
        "",
        f"Installed Version: {installed}",
        f"Latest Version:    {latest}",
        "",
        "A new QuantVex release is available.",
        "To update, run 'quantvex update' whenever you wish.",
    ]
    inner_width = max(map(len, lines))
    border = f"+-{'-' * inner_width}-+"
    framed_lines = [
        border,
        *(f"| {line.ljust(inner_width)} |" for line in lines),
        border,
    ]
    experience.message("\n".join(framed_lines))


def perform_update(layout: dict[str, Path], *, development: bool) -> int:
    """Download, validate, back up and apply an official or main-branch update."""
    root = layout["root"].resolve()
    data_root = layout["data_root"]
    if data_root.is_symlink() or not data_root.resolve().is_relative_to(root):
        raise UpdateError("The Data directory must remain inside the QuantVex project.")
    from installation.manifest import (
        build_manifest,
        manifest_path,
        read_manifest,
        write_manifest,
    )

    install_path = manifest_path(layout)
    try:
        installation_manifest = (
            read_manifest(layout) if install_path.is_file() else build_manifest(layout)
        )
    except RuntimeError as exc:
        raise UpdateError(str(exc)) from exc
    if development and installation_manifest["installation"]["type"] != "dev":
        raise UpdateError(
            "'quantvex update --main' is available only for developer installations."
        )

    channel, commit, version = resolve_source(development=development)
    experience = _experience()
    state = _read_update_state(data_root)

    installed_commit = installation_manifest["installation"].get("commit_id")
    if development:
        installed_commit = _local_git_commit(root) or installed_commit
        already_current = installed_commit == commit
    else:
        installed_release = installation_manifest["installation"].get("version")
        if installed_release in (None, "", "unknown"):
            installed_release = state.get("last_release_tag")
        if installed_release in (None, "", "unknown"):
            policy_path = layout["environment"] / "manifests" / "update_manifest.json"
            try:
                installed_policy = json.loads(policy_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise UpdateError(
                    "The installed release information could not be verified."
                ) from exc
            installed_release = installed_policy.get("release_version")
        already_current = installed_release == version

    if already_current:
        experience.success("QuantVex is already up to date.")
        return 0

    # A verified recovery point is mandatory before downloading or applying
    # any update payload. If backup creation/verification fails, stop here.
    experience.section("Preparing QuantVex update")
    backup = create_backup(root, data_root)
    experience.success("A recovery backup has been created and verified.")

    commit_data = _request_json(f"{API_ROOT}/git/commits/{commit}")
    tree_sha = commit_data.get("tree", {}).get("sha")
    if not isinstance(tree_sha, str) or len(tree_sha) != 40:
        raise UpdateError("GitHub did not provide a valid source tree identity.")
    tree_data = _request_json(f"{API_ROOT}/git/trees/{tree_sha}?recursive=1")
    if tree_data.get("truncated") or not isinstance(tree_data.get("tree"), list):
        raise UpdateError("GitHub's source tree could not be completely verified.")
    trusted_tree = {
        entry["path"]: entry["sha"]
        for entry in tree_data["tree"]
        if isinstance(entry, dict)
        and entry.get("type") == "blob"
        and isinstance(entry.get("path"), str)
        and isinstance(entry.get("sha"), str)
    }
    experience.section("Updating QuantVex")
    experience.message("A new update is available. Installing it now.")

    temp_parent = layout["environment"] / "temp"
    temp_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="qv-update-", dir=temp_parent) as temporary:
        work = Path(temporary)
        archive_path = work / "source.zip"
        extracted = work / "source"
        extracted.mkdir()
        _download_archive(commit, archive_path)
        try:
            with zipfile.ZipFile(archive_path) as archive:
                _prefix, members = _safe_archive_members(archive)
                for member in members:
                    relative = PurePosixPath(member.filename)
                    if len(relative.parts) == 1:
                        continue
                    destination = extracted.joinpath(*relative.parts[1:])
                    if not destination.resolve().is_relative_to(extracted.resolve()):
                        raise UpdateError(
                            "The update archive contains a path traversal."
                        )
                    if member.is_dir():
                        destination.mkdir(parents=True, exist_ok=True)
                    else:
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        with (
                            archive.open(member) as source,
                            destination.open("wb") as output,
                        ):
                            shutil.copyfileobj(source, output)
        except (zipfile.BadZipFile, OSError) as exc:
            raise UpdateError(
                f"The downloaded update archive is invalid: {exc}"
            ) from exc

        policy_path = extracted / Path(*PurePosixPath(MANIFEST_PATH).parts)
        if not policy_path.is_file():
            raise UpdateError("The update source is missing its update manifest.")
        try:
            policy = json.loads(policy_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise UpdateError("The update manifest is invalid.") from exc

        manifest = build_release_manifest(
            extracted,
            policy,
            channel=channel,
            commit=commit,
            version=version,
            trusted_tree=trusted_tree,
        )
        if not manifest["files"]:
            raise UpdateError("The update manifest contains no managed files.")

        try:
            _apply_archive(extracted, root, manifest)
            _reconcile_dependencies(
                root,
                manifest,
                development=installation_manifest["installation"]["type"] == "dev",
            )
            updated_installation = {
                "schema_version": installation_manifest["schema_version"],
                "updated_at": datetime.now(UTC).isoformat(),
                "installation": {
                    **installation_manifest["installation"],
                    "version": version,
                    "commit_id": commit,
                    "channel": channel,
                },
                "capabilities": installation_manifest.get("capabilities", {}),
            }
            write_manifest(layout, updated_installation)
        except Exception as exc:
            try:
                _restore_backup(
                    backup, root, manifest["managed_roots"], manifest["exclude_paths"]
                )
                previous_policy = json.loads(
                    (root / Path(*PurePosixPath(MANIFEST_PATH).parts)).read_text(
                        encoding="utf-8"
                    )
                )
                _reconcile_dependencies(
                    root,
                    {
                        "runtime": previous_policy.get("runtime", {}),
                        "dependencies": previous_policy.get("dependencies", {}),
                        "tools": previous_policy.get("tools", {}),
                    },
                    development=installation_manifest["installation"]["type"] == "dev",
                )
            except Exception as restore_error:  # noqa: BLE001 - restoration must catch any failure
                raise UpdateError(
                    f"Update failed ({exc}); automatic restoration also failed "
                    f"({restore_error}). Your backup is available at "
                    f"{backup.relative_to(root)}."
                ) from exc
            raise UpdateError(
                f"Update failed and the previous managed files were restored. "
                f"Backup: {backup.relative_to(root)}. Cause: {exc}"
            ) from exc

        try:
            manifest_dir = data_root / "update" / "manifests"
            manifest_dir.mkdir(parents=True, exist_ok=True)
            manifest_file = manifest_dir / f"{channel}_{version.replace('/', '_')}.json"
            manifest_file.write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            _write_update_state(
                data_root, channel=channel, version=version, commit=commit
            )
        except OSError as exc:
            experience.warning(
                "The update succeeded, but its local update record could not be saved."
            )
            experience.diagnostic(f"Update record write failed: {exc}")
        experience.success("QuantVex updated successfully.")
        experience.diagnostic(f"Verified recovery backup retained at: {backup}")
    return 0


def _experience() -> Any:
    import cli_experience

    return cli_experience


def main(layout: dict[str, Path], *, development: bool = False) -> int:
    try:
        return perform_update(layout, development=development)
    except UpdateError as exc:
        if str(exc) == "No official QuantVex release is published yet.":
            _experience().success("QuantVex is already up to date.")
            return 0
        else:
            _experience().error(
                "QuantVex could not be updated.",
                next_step=(
                    "Review the details and try again. Your existing installation "
                    "has been left unchanged where possible."
                ),
                exc=exc,
            )
        return 1
    except (OSError, zipfile.BadZipFile) as exc:
        _experience().error(
            "QuantVex could not be updated.",
            next_step=(
                "Review the details and try again. Your existing installation "
                "has been left unchanged where possible."
            ),
            exc=exc,
        )
        return 1
