"""Safe, standard-library-only discovery and verification of managed runtimes.

This is the foundation for moving environment ownership into Python. It does
not install, repair, or mutate the application environment yet.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from core.control_center.platform_utils import PlatformInfo
from core.control_center.platform import PlatformContext, detect_platform_context, get_platform_adapter


class RuntimeErrorBase(RuntimeError):
    """Base error for managed-runtime operations."""


class RuntimeDiscoveryError(RuntimeErrorBase):
    """Raised when the project or its pinned runtime cannot be resolved."""


class RuntimeLockError(RuntimeErrorBase):
    """Raised when another QuantVex process owns a runtime operation lock."""


@dataclass(frozen=True)
class RuntimePaths:
    project_root: Path
    runtime_root: Path
    python_root: Path
    tools_root: Path
    environment_root: Path
    state_root: Path
    temp_root: Path
    manifest_file: Path
    lock_file: Path

    @classmethod
    def from_project_root(cls, project_root: Path | str) -> "RuntimePaths":
        root = Path(project_root).expanduser().resolve()
        runtime = root / "essentials" / "runtime"
        manifest = runtime / "manifests" / "bootstrap_manifest.json"
        if not (root / "core" / "control_center" / "core" / "cli" / "main.py").is_file():
            raise RuntimeDiscoveryError(f"Not a QuantVex project root: {root}")
        if not manifest.is_file():
            raise RuntimeDiscoveryError(f"QuantVex runtime manifest is missing: {manifest}")
        return cls(
            project_root=root,
            runtime_root=runtime,
            python_root=runtime / "python",
            tools_root=runtime / "tools",
            environment_root=runtime / "environment",
            state_root=runtime / "state",
            temp_root=runtime / "temp",
            manifest_file=manifest,
            lock_file=runtime / "state" / "runtime-manager.lock",
        )


@dataclass(frozen=True)
class RuntimeProbe:
    executable: Path
    version: str
    implementation: str
    machine: str


class RuntimeManager:
    """Resolve and verify only runtimes stored inside the current project."""

    def __init__(
        self,
        project_root: Path | str,
        *,
        platform_info: PlatformInfo | None = None,
        platform_context: PlatformContext | None = None,
        command_timeout: float = 15.0,
    ) -> None:
        self.paths = RuntimePaths.from_project_root(project_root)
        if platform_context is not None:
            self.context = platform_context
        elif platform_info is not None:
            # Keep the existing injectable PlatformInfo API for deterministic callers.
            self.context = PlatformContext(
                execution_os=platform_info.system,
                architecture=platform_info.architecture,
                is_wsl=False,
                host_os=None,
                wsl_version=None,
            )
        else:
            self.context = detect_platform_context()
        self.adapter = get_platform_adapter(self.context)
        self.platform = platform_info or self.adapter.info
        self.command_timeout = command_timeout
        self._manifest: dict[str, Any] | None = None

    @property
    def manifest(self) -> dict[str, Any]:
        if self._manifest is None:
            try:
                value = json.loads(self.paths.manifest_file.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                raise RuntimeDiscoveryError(f"Unable to read the pinned runtime manifest: {exc}") from exc
            if not isinstance(value, dict) or value.get("schema_version") != 1:
                raise RuntimeDiscoveryError("The pinned runtime manifest has an unsupported schema.")
            for key in ("python_version", "uv_version"):
                if not isinstance(value.get(key), str) or not value[key].strip():
                    raise RuntimeDiscoveryError(f"The pinned {key.replace('_', ' ')} is missing from the runtime manifest.")
            self._manifest = value
        return self._manifest

    @property
    def python_version(self) -> str:
        return str(self.manifest["python_version"])

    @property
    def uv_version(self) -> str:
        return str(self.manifest["uv_version"])

    @property
    def uv_executable(self) -> Path:
        return self.adapter.executable_path(self.paths.tools_root / "uv", "uv")

    def _candidate_python_paths(self) -> list[Path]:
        """Enumerate candidates only below essentials/runtime/python."""
        if not self.paths.python_root.is_dir():
            return []
        candidates: set[Path] = set()
        try:
            for path in self.paths.python_root.rglob(self.adapter.info.python_executable):
                if path.is_file():
                    candidates.add(path)
            if self.platform.system != "windows":
                for path in self.paths.python_root.rglob("python"):
                    if path.is_file():
                        candidates.add(path)
        except OSError as exc:
            raise RuntimeDiscoveryError(f"Unable to inspect the managed Python directory: {exc}") from exc
        return sorted(candidates, key=lambda item: (len(item.parts), str(item).casefold()))

    def probe_python(self, executable: Path | str) -> RuntimeProbe | None:
        """Probe a candidate in isolated mode; never consult site packages or user config."""
        candidate = Path(executable).resolve()
        try:
            candidate.relative_to(self.paths.python_root.resolve())
        except ValueError:
            return None
        if not candidate.is_file():
            return None
        code = (
            "import json, platform; "
            "print(json.dumps({'version': platform.python_version(), "
            "'implementation': platform.python_implementation(), "
            "'machine': platform.machine()}))"
        )
        try:
            result = self.adapter.run(
                [candidate, "-I", "-S", "-c", code],
                cwd=self.paths.project_root,
                env=self.child_environment(create_directories=False),
                timeout=self.command_timeout,
                capture_output=True,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if result.returncode != 0:
            return None
        try:
            details = json.loads(result.stdout.strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError, TypeError):
            return None
        version = str(details.get("version", ""))
        machine = str(details.get("machine", "")).casefold()
        machine = {"amd64": "x86_64", "x64": "x86_64", "aarch64": "arm64"}.get(machine, machine)
        if version != self.python_version or machine != self.platform.architecture:
            return None
        return RuntimeProbe(
            executable=candidate,
            version=version,
            implementation=str(details.get("implementation", "")),
            machine=machine,
        )

    def find_managed_python(self) -> RuntimeProbe:
        """Return a verified project-local base Python; never fall back to PATH."""
        for candidate in self._candidate_python_paths():
            probe = self.probe_python(candidate)
            if probe is not None:
                return probe
        raise RuntimeDiscoveryError(
            f"Pinned Python {self.python_version} was not found or failed verification "
            f"inside {self.paths.python_root}."
        )

    def child_environment(self, *, create_directories: bool = True) -> dict[str, str]:
        """Build isolated child-process settings rooted in this project."""
        cache = self.paths.runtime_root / "packages" / "cache"
        python_cache = self.paths.runtime_root / "packages" / "python-cache"
        xdg = self.paths.runtime_root / "xdg"
        directories = (
            cache, python_cache, self.paths.python_root, self.paths.tools_root,
            self.paths.temp_root, xdg / "config", xdg / "data",
        )
        if create_directories:
            for directory in directories:
                directory.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env.update({
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "UV_CACHE_DIR": str(cache),
            "UV_PYTHON_CACHE_DIR": str(python_cache),
            "UV_PYTHON_INSTALL_DIR": str(self.paths.python_root),
            "UV_PYTHON_BIN_DIR": str(self.paths.tools_root / "uv" / "python-bin"),
            "UV_PYTHON_INSTALL_BIN": "0",
            "UV_PYTHON_INSTALL_REGISTRY": "0",
            "UV_PYTHON_NO_REGISTRY": "1",
            "UV_PYTHON_PREFERENCE": "only-managed",
            "UV_NO_CONFIG": "1",
            "UV_NO_SYSTEM_CONFIG": "1",
            "UV_NO_PROGRESS": "1",
            "XDG_CACHE_HOME": str(cache),
            "XDG_CONFIG_HOME": str(xdg / "config"),
            "XDG_DATA_HOME": str(xdg / "data"),
            "TMPDIR": str(self.paths.temp_root),
            "TMP": str(self.paths.temp_root),
            "TEMP": str(self.paths.temp_root),
        })
        return env

    def run_managed(
        self,
        arguments: Sequence[str],
        *,
        timeout: float | None = None,
        capture_output: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        """Run a child command with verified managed Python as its executable."""
        probe = self.find_managed_python()
        return self.adapter.run(
            [probe.executable, *map(str, arguments)],
            cwd=self.paths.project_root,
            env=self.child_environment(),
            timeout=self.command_timeout if timeout is None else timeout,
            capture_output=capture_output,
        )

    def dispatch_cli(
        self,
        arguments: Sequence[str],
        *,
        timeout: float | None = None,
        capture_output: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        """Run the QuantVex control CLI with verified base Python.

        This deliberately does not use the application virtual environment.
        It therefore remains available to inspect and repair that environment.
        stdin/stdout/stderr are inherited by default so interactive CLI commands
        behave normally; callers may enable capture_output for tests.
        """
        cli_file = (
            self.paths.project_root
            / "core" / "control_center" / "core" / "cli" / "main.py"
        )
        if not cli_file.is_file():
            raise RuntimeDiscoveryError(f"QuantVex control CLI is missing: {cli_file}")
        probe = self.find_managed_python()
        return self.adapter.run(
            [probe.executable, "-B", cli_file, *map(str, arguments)],
            cwd=self.paths.project_root,
            env=self.child_environment(),
            timeout=self.command_timeout if timeout is None else timeout,
            capture_output=capture_output,
        )

    def write_json_atomic(self, destination: Path | str, payload: dict[str, Any]) -> None:
        """Atomically publish JSON without exposing a partially written state file."""
        target = Path(destination).resolve()
        try:
            target.relative_to(self.paths.runtime_root.resolve())
        except ValueError as exc:
            raise RuntimeErrorBase("Runtime state writes must remain inside essentials/runtime.") from exc
        target.parent.mkdir(parents=True, exist_ok=True)
        encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise

    def acquire_lock(self, *, stale_after: float = 6 * 60 * 60) -> "RuntimeOperationLock":
        return RuntimeOperationLock(self.paths.lock_file, stale_after=stale_after)


class RuntimeOperationLock:
    """Cross-process exclusive lock using atomic file creation.

    A lock is never stolen while its recorded owner is alive. Old locks are
    reclaimed only when their PID is no longer alive on this host.
    """

    def __init__(self, path: Path, *, stale_after: float) -> None:
        self.path = path
        self.stale_after = stale_after
        self._owned = False

    @staticmethod
    def _pid_alive(pid: int) -> bool:
        if pid <= 0:
            return False
        try:
            os.kill(pid, 0)
            return True
        except PermissionError:
            return True
        except ProcessLookupError:
            return False
        except OSError:
            return False

    def __enter__(self) -> "RuntimeOperationLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        record = {"pid": os.getpid(), "created_at": time.time()}
        for attempt in range(2):
            try:
                descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                record_valid = True
                try:
                    existing = json.loads(self.path.read_text(encoding="utf-8"))
                    pid = int(existing.get("pid", -1))
                    created = float(existing.get("created_at", 0))
                    record_valid = pid > 0 and created > 0
                except (OSError, ValueError, TypeError, json.JSONDecodeError):
                    # A newly created lock may be observed before its owner has
                    # finished writing the record. Use its filesystem timestamp
                    # rather than treating an empty/incomplete file as stale.
                    pid = -1
                    record_valid = False
                    try:
                        created = self.path.stat().st_mtime
                    except OSError:
                        created = time.time()
                if self._pid_alive(pid):
                    raise RuntimeLockError(f"Another QuantVex runtime operation is active (PID {pid}).")
                if not record_valid and time.time() - created < self.stale_after:
                    raise RuntimeLockError("A previous runtime lock is incomplete; manual inspection is required.")
                self.path.unlink(missing_ok=True)
                if attempt == 1:
                    break
            else:
                with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                    json.dump(record, stream)
                    stream.flush()
                    os.fsync(stream.fileno())
                self._owned = True
                return self
        raise RuntimeLockError("Unable to acquire the QuantVex runtime operation lock.")

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        if not self._owned:
            return
        try:
            existing = json.loads(self.path.read_text(encoding="utf-8"))
            if int(existing.get("pid", -1)) == os.getpid():
                self.path.unlink(missing_ok=True)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            # Never remove a lock whose ownership cannot be established.
            pass
        finally:
            self._owned = False
