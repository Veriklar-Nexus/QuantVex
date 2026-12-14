"""Python-owned runtime provisioning and application environment preparation.

All managed artifacts remain under essentials/runtime. Native bootstrap scripts
remain in place as the temporary first-Python bridge during this migration.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import threading
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from core.control_center.runtime.manager import (
    RuntimeDiscoveryError,
    RuntimeManager,
    RuntimeErrorBase,
)
from core.control_center.validation.validators import validate_environment_state


class RuntimePreparationError(RuntimeErrorBase):
    """Raised when a pinned runtime component cannot be safely prepared."""


def _remove_tree_without_following_reparse_points(path: Path) -> None:
    """Remove a runtime tree without traversing symlinks or Windows reparse points.

    A venv created under WSL can contain Linux symlinks that Windows exposes as
    reparse points. Windows Python may not recognize those as ordinary symlinks,
    and shutil.rmtree can fail while trying to scan them during an OS switch.
    """
    try:
        info = path.lstat()
    except FileNotFoundError:
        return

    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    is_reparse_point = bool(getattr(info, "st_file_attributes", 0) & reparse_flag)
    if stat.S_ISLNK(info.st_mode) or is_reparse_point:
        if stat.S_ISDIR(info.st_mode):
            os.rmdir(path)
        else:
            path.unlink()
        return

    if stat.S_ISDIR(info.st_mode):
        with os.scandir(path) as entries:
            for entry in entries:
                _remove_tree_without_following_reparse_points(Path(entry.path))
        os.rmdir(path)
    else:
        path.unlink()


@dataclass(frozen=True)
class RuntimePreparationResult:
    uv_action: str
    python_action: str
    venv_action: str
    dependency_action: str
    python_executable: Path
    venv_python: Path
    state_file: Path


class RuntimePreparer:
    """Install and verify pinned uv/Python, venv, dependencies, and state."""

    def __init__(
        self,
        manager: RuntimeManager,
        *,
        progress: Callable[[str], None] | None = None,
        timeout: float = 120.0,
    ) -> None:
        self.manager = manager
        self.progress = progress or (lambda _message: None)
        self.timeout = timeout

    @property
    def platform_key(self) -> str:
        return self.manager.platform.platform_key

    @property
    def manifest(self) -> dict:
        value = self.manager.manifest
        uv = value.get("uv")
        if not isinstance(uv, dict):
            raise RuntimePreparationError("Pinned uv platform records are missing.")
        record = uv.get(self.platform_key)
        required = ("url", "sha256", "archive", "executable")
        if not isinstance(record, dict) or any(not isinstance(record.get(k), str) or not record[k] for k in required):
            raise RuntimePreparationError(f"No complete pinned uv artifact is declared for {self.platform_key}.")
        if not record["url"].startswith("https://github.com/astral-sh/uv/releases/"):
            raise RuntimePreparationError("The pinned uv download URL is outside the official release host.")
        if len(record["sha256"]) != 64 or any(c not in "0123456789abcdefABCDEF" for c in record["sha256"]):
            raise RuntimePreparationError("The pinned uv SHA-256 digest is invalid.")
        if record["archive"] not in ("zip", "tar.gz"):
            raise RuntimePreparationError("The pinned uv archive type is unsupported.")
        return record

    @property
    def uv_path(self) -> Path:
        return self.manager.uv_executable

    @property
    def python_install_root(self) -> Path:
        return self.manager.paths.python_root

    @property
    def venv_root(self) -> Path:
        return self.manager.paths.environment_root / ".venv"

    @property
    def venv_python(self) -> Path:
        return self.manager.adapter.executable_path(self.venv_root / "bin", "python") if self.manager.platform.system != "windows" else self.venv_root / "Scripts" / "python.exe"

    @property
    def lock_path(self) -> Path:
        relative = self.manager.manifest.get("dependency_lock")
        if not isinstance(relative, str) or not relative or Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise RuntimePreparationError("The dependency lockfile path in the runtime manifest is invalid.")
        target = (self.manager.paths.runtime_root / relative).resolve()
        try:
            target.relative_to(self.manager.paths.runtime_root.resolve())
        except ValueError as exc:
            raise RuntimePreparationError("The dependency lockfile escapes essentials/runtime.") from exc
        if not target.is_file():
            raise RuntimePreparationError(f"The pinned dependency lockfile is missing: {target}")
        return target

    def _run(self, args: list[str], *, timeout: float | None = None, spinner_label: str | None = None, success_label: str | None = None):
        stop_spinner = threading.Event()
        spinner_thread = None
        if spinner_label and getattr(sys.stdout, "isatty", lambda: False)():
            def animate() -> None:
                frames = "|/-\\"
                index = 0
                while not stop_spinner.wait(0.12):
                    sys.stdout.write(f"\r  {frames[index % len(frames)]} {spinner_label}")
                    sys.stdout.flush()
                    index += 1
            sys.stdout.write(f"\r  | {spinner_label}")
            sys.stdout.flush()
            spinner_thread = threading.Thread(target=animate, daemon=True)
            spinner_thread.start()
        try:
            result = self.manager.adapter.run(
                args,
                cwd=self.manager.paths.project_root,
                env=self.manager.child_environment(),
                timeout=self.timeout if timeout is None else timeout,
                capture_output=True,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise RuntimePreparationError(f"Could not run {Path(args[0]).name}: {exc}") from exc
        finally:
            if spinner_thread is not None:
                stop_spinner.set()
                spinner_thread.join()
                sys.stdout.write("\r" + (" " * 60) + "\r")
                sys.stdout.flush()
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise RuntimePreparationError(
                f"{Path(args[0]).name} failed with exit code {result.returncode}: {detail[-3000:]}"
            )
        if spinner_thread is not None and success_label:
            print(f"  {chr(0x2713)} {success_label}")
        return result

    def _with_spinner(self, label: str, operation, *, success_label: str):
        stop_spinner = threading.Event()
        spinner_thread = None
        if getattr(sys.stdout, "isatty", lambda: False)():
            def animate() -> None:
                frames = "|/-\\"
                index = 0
                while not stop_spinner.wait(0.12):
                    sys.stdout.write(f"\r  {frames[index % len(frames)]} {label}")
                    sys.stdout.flush()
                    index += 1
            sys.stdout.write(f"\r  | {label}")
            sys.stdout.flush()
            spinner_thread = threading.Thread(target=animate, daemon=True)
            spinner_thread.start()
        succeeded = False
        try:
            result = operation()
            succeeded = True
            return result
        finally:
            if spinner_thread is not None:
                stop_spinner.set()
                spinner_thread.join()
                sys.stdout.write("\r" + (" " * 60) + "\r")
                sys.stdout.flush()
                if succeeded:
                    print(f"  {chr(0x2713)} {success_label}")

    def _download_uv_archive(self, destination: Path, url: str) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".partial")
        digest = hashlib.sha256()
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "QuantVex-RuntimeManager/1"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response, temporary.open("wb") as output:
                final_url = response.geturl()
                if not final_url.startswith("https://github.com/") and not final_url.startswith("https://release-assets.githubusercontent.com/"):
                    raise RuntimePreparationError("uv download redirected to an untrusted host.")
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
                    output.write(chunk)
                output.flush()
                os.fsync(output.fileno())
        except (OSError, urllib.error.URLError, TimeoutError) as exc:
            temporary.unlink(missing_ok=True)
            raise RuntimePreparationError(f"Unable to download the pinned uv archive: {exc}") from exc
        expected = self.manifest["sha256"].casefold()
        if digest.hexdigest() != expected:
            temporary.unlink(missing_ok=True)
            raise RuntimePreparationError("Downloaded uv archive failed SHA-256 verification.")
        os.replace(temporary, destination)

    def _extract_uv_executable(self, archive: Path, executable_name: str, destination: Path) -> None:
        staged = destination.with_name(destination.name + ".new")
        staged.unlink(missing_ok=True)
        found = False
        try:
            if archive.name.endswith(".zip"):
                with zipfile.ZipFile(archive) as package:
                    matches = [item for item in package.infolist() if Path(item.filename).name == executable_name and not item.is_dir()]
                    if len(matches) != 1:
                        raise RuntimePreparationError("Verified uv archive does not contain exactly one expected executable.")
                    info = matches[0]
                    if info.file_size > 100 * 1024 * 1024:
                        raise RuntimePreparationError("uv executable in the archive exceeds the allowed size.")
                    with package.open(info) as source, staged.open("wb") as output:
                        shutil.copyfileobj(source, output)
                    found = True
            else:
                with tarfile.open(archive, "r:gz") as package:
                    matches = [item for item in package.getmembers() if item.isfile() and Path(item.name).name == executable_name]
                    if len(matches) != 1:
                        raise RuntimePreparationError("Verified uv archive does not contain exactly one expected executable.")
                    member = matches[0]
                    if member.size > 100 * 1024 * 1024:
                        raise RuntimePreparationError("uv executable in the archive exceeds the allowed size.")
                    source = package.extractfile(member)
                    if source is None:
                        raise RuntimePreparationError("Unable to read uv executable from the verified archive.")
                    with source, staged.open("wb") as output:
                        shutil.copyfileobj(source, output)
                    found = True
            if not found:
                raise RuntimePreparationError("The uv executable could not be extracted.")
            if self.manager.platform.system != "windows":
                staged.chmod(staged.stat().st_mode | stat.S_IXUSR)
            probe = self._run([str(staged), "--version"])
            if not probe.stdout.strip().startswith(f"uv {self.manager.uv_version}"):
                raise RuntimePreparationError("Staged uv executable does not match the pinned version.")
            os.replace(staged, destination)
        finally:
            staged.unlink(missing_ok=True)

    def ensure_uv(self) -> str:
        try:
            result = self._run([str(self.uv_path), "--version"], timeout=15)
            if result.stdout.strip().startswith(f"uv {self.manager.uv_version}"):
                return "reused"
        except RuntimePreparationError:
            pass

        record = self.manifest
        downloads = self.manager.paths.runtime_root / "packages" / "downloads"
        archive = downloads / f"uv-{self.manager.uv_version}-{self.platform_key}.{record['archive']}"
        downloads.mkdir(parents=True, exist_ok=True)
        if archive.is_file():
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            if digest != record["sha256"].casefold():
                archive.rename(archive.with_name(archive.name + ".invalid"))
        if not archive.is_file():
            self.progress("Downloading pinned runtime tools...")
            self._with_spinner("Downloading runtime tools...", lambda: self._download_uv_archive(archive, record["url"]))
        self.progress("Installing pinned runtime tools...")
        self.uv_path.parent.mkdir(parents=True, exist_ok=True)
        self._with_spinner("Installing runtime tools...", lambda: self._extract_uv_executable(archive, record["executable"], self.uv_path))
        return "installed"

    def ensure_managed_python(self) -> tuple[str, Path]:
        try:
            probe = self.manager.find_managed_python()
            return "reused", probe.executable
        except RuntimeDiscoveryError:
            pass
        self._run(
            [str(self.uv_path), "python", "install", self.manager.python_version],
            timeout=900,
            spinner_label=f"Installing Python {self.manager.python_version}...",
            success_label=f"Python {self.manager.python_version} is ready",
        )
        try:
            probe = self.manager.find_managed_python()
        except RuntimeDiscoveryError as exc:
            raise RuntimePreparationError("Installed managed Python failed version/architecture verification.") from exc
        return "installed", probe.executable

    def _venv_python_for(self, venv: Path) -> Path:
        if self.manager.platform.system == "windows":
            return venv / "Scripts" / "python.exe"
        return venv / "bin" / "python"

    def _validate_venv(self, python: Path) -> bool:
        if not python.is_file():
            return False
        code = "import json,platform,sys; print(json.dumps({'version':platform.python_version(),'base':sys.base_prefix,'prefix':sys.prefix}))"
        try:
            result = self._run([str(python), "-I", "-S", "-c", code], timeout=15)
            info = json.loads(result.stdout.strip().splitlines()[-1])
        except (RuntimePreparationError, json.JSONDecodeError, IndexError, OSError):
            return False
        try:
            Path(info["base"]).resolve().relative_to(self.python_install_root.resolve())
            return (
                info["version"] == self.manager.python_version
                and Path(info["prefix"]).resolve() == python.parent.parent.resolve()
            )
        except (KeyError, ValueError, OSError):
            return False

    def _sync_dependencies(self, python: Path) -> str:
        dry_run = self._run([str(self.uv_path), "pip", "sync", "--dry-run", "--python", str(python), str(self.lock_path)])
        if "Would make no changes" in dry_run.stdout + dry_run.stderr:
            return "reused"

        self._run([str(self.uv_path), "pip", "sync", "--python", str(python), str(self.lock_path)], timeout=1800, spinner_label="Synchronizing application dependencies...", success_label="Application dependencies are ready")
        return "synchronized"

    def _product_version(self) -> str:
        path = self.manager.paths.project_root / "core" / "control_center" / "app" / "version.json"
        try:
            value = json.loads(path.read_text(encoding="utf-8-sig"))
            version = value.get("version")
        except (OSError, json.JSONDecodeError, AttributeError) as exc:
            raise RuntimePreparationError(f"Unable to read QuantVex product version: {exc}") from exc
        if not isinstance(version, str) or not version:
            raise RuntimePreparationError("QuantVex product version is missing.")
        return version

    def _registration(self) -> dict:
        path = self.manager.paths.project_root / "data" / "registration" / "registration.json"
        try:
            value = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimePreparationError(f"Project registration is unavailable: {exc}") from exc
        if not isinstance(value, dict) or not isinstance(value.get("project_id"), str):
            raise RuntimePreparationError("Project registration is invalid.")
        return value

    def _write_state(self, python: Path) -> Path:
        registration = self._registration()
        lock = self.lock_path
        stat_result = lock.stat()
        state = {
            "schema_version": 2,
            "project_id": registration["project_id"],
            "product_version": self._product_version(),
            "lockfile_size": stat_result.st_size,
            "lockfile_mtime": int(stat_result.st_mtime),
            "project_root": str(self.manager.paths.project_root),
            "platform": self.platform_key,
            "python_version": self.manager.python_version,
            "uv_version": self.manager.uv_version,
            "venv": "essentials/runtime/environment/.venv",
            "lockfile": "essentials/runtime/" + str(self.manager.manifest["dependency_lock"]).replace("\\", "/"),
            "verified_at_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        }
        target = self.manager.paths.state_root / "environment.json"
        self.manager.write_json_atomic(target, state)
        valid, _, reason = validate_environment_state(
            target,
            expected_project_id=registration["project_id"],
            project_root=self.manager.paths.project_root,
            expected_platform=self.platform_key,
            expected_product_version=state["product_version"],
            expected_python_version=self.manager.python_version,
            expected_uv_version=self.manager.uv_version,
            lock_path=lock,
            expected_venv=state["venv"],
            expected_lockfile=state["lockfile"],
        )
        if not valid:
            raise RuntimePreparationError(f"Environment state failed read-back verification: {reason}")
        return target

    def prepare(self) -> RuntimePreparationResult:
        """Prepare runtime components under one exclusive operation lock."""
        with self.manager.acquire_lock():
            self.progress("Checking runtime tools...")
            uv_action = self._with_spinner("Preparing runtime tools...", self.ensure_uv, success_label="Runtime tools are ready")
            if not getattr(sys.stdout, "isatty", lambda: False)():
                self.progress("Runtime tools are ready")

            self.progress(f"Checking Python {self.manager.python_version}...")
            python_action, base_python = self.ensure_managed_python()
            self.progress(f"Python {self.manager.python_version} is ready")

            self.progress("Checking the application virtual environment...")
            venv_action = "reused"
            venv_python = self._venv_python_for(self.venv_root)

            if not self._validate_venv(venv_python):
                venv_action = "created"

                stage = self.venv_root.with_name(f".venv.stage-{os.getpid()}")
                backup = self.venv_root.with_name(f".venv.backup-{os.getpid()}")
                if stage.exists():
                    shutil.rmtree(stage)
                if backup.exists():
                    raise RuntimePreparationError(f"An earlier environment backup requires inspection: {backup}")
                try:
                    self._run([str(self.uv_path), "venv", "--python", str(base_python), str(stage)], timeout=300, spinner_label="Preparing application virtual environment...", success_label="Application virtual environment is ready")
                    stage_python = self._venv_python_for(stage)
                    if not self._validate_venv(stage_python):
                        raise RuntimePreparationError("Newly created virtual environment failed validation.")
                    if self.venv_root.exists():
                        os.replace(self.venv_root, backup)
                    os.replace(stage, self.venv_root)
                    if backup.exists():
                        _remove_tree_without_following_reparse_points(backup)
                    venv_python = self._venv_python_for(self.venv_root)
                except BaseException:
                    if not self.venv_root.exists() and backup.exists():
                        os.replace(backup, self.venv_root)
                    if stage.exists():
                        shutil.rmtree(stage, ignore_errors=True)
                    raise

            if venv_action == "reused" or not getattr(sys.stdout, "isatty", lambda: False)():
                self.progress("Application virtual environment is ready")
            self.progress("Checking application dependencies...")
            dependency_action = self._sync_dependencies(venv_python)
            if dependency_action == "reused" or not getattr(sys.stdout, "isatty", lambda: False)():
                self.progress("Application dependencies are ready")

            if not self._validate_venv(venv_python):
                raise RuntimePreparationError("Application virtual environment failed final verification.")
            state_file = self._write_state(venv_python)
            return RuntimePreparationResult(
                uv_action=uv_action,
                python_action=python_action,
                venv_action=venv_action,
                dependency_action=dependency_action,
                python_executable=base_python,
                venv_python=venv_python,
                state_file=state_file,
            )
