"""Python-owned project and host identity setup.

This module preserves the existing schema-v1 identity records. It is additive:
native setup entry points remain authoritative until the migration is proven.
"""
from __future__ import annotations

import json
import os
import platform
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.control_center.platform import PlatformContext, detect_platform_context


class IdentitySetupError(RuntimeError):
    """Raised when project identity cannot be safely read or persisted."""


@dataclass(frozen=True)
class IdentityPaths:
    project_root: Path
    registration_directory: Path
    registration_file: Path
    system_info_file: Path

    @classmethod
    def from_project_root(cls, project_root: Path | str) -> "IdentityPaths":
        root = Path(project_root).expanduser().resolve()
        if not (root / "core" / "control_center" / "core" / "cli" / "main.py").is_file():
            raise IdentitySetupError(f"Not a QuantVex project root: {root}")
        directory = root / "data" / "registration"
        return cls(root, directory, directory / "registration.json", directory / "system_info.json")


@dataclass(frozen=True)
class IdentitySetupResult:
    project_id: str
    project_location: str
    registration_action: str
    system_info_action: str
    system_info: dict[str, Any]


def _location_key(value: str, *, windows: bool) -> str:
    path = Path(value).expanduser().resolve(strict=False)
    rendered = str(path)
    return rendered.casefold() if windows else rendered


def _read_json_object(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise IdentitySetupError(f"Cannot read {path.name}: {exc}") from exc
    if not isinstance(value, dict):
        raise IdentitySetupError(f"{path.name} must contain a JSON object.")
    return value


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _current_os_version(execution_os: str) -> str:
    if execution_os == "macos":
        version = platform.mac_ver()[0]
        return version or platform.release() or "unknown"
    return platform.release() or "unknown"


class IdentitySetup:
    """Repeat-safe host identification and project registration."""

    def __init__(
        self,
        project_root: Path | str,
        *,
        context: PlatformContext | None = None,
        os_version: str | None = None,
    ) -> None:
        self.paths = IdentityPaths.from_project_root(project_root)
        self.context = context or detect_platform_context()
        self.os_version = os_version if os_version is not None else _current_os_version(
            self.context.execution_os
        )

    @property
    def expected_system_info(self) -> dict[str, Any]:
        context = self.context
        return {
            "schema_version": 1,
            "status": "success",
            "stage": "system_detection",
            "data": {
                "os": context.execution_os,
                "architecture": context.architecture,
                "os_version": self.os_version,
                "execution_environment": "wsl" if context.is_wsl else "native",
                "platform": context.platform_key,
            },
            "errors": [],
        }

    def _update_system_info(self) -> str:
        current = _read_json_object(self.paths.system_info_file)
        expected = self.expected_system_info
        if current == expected:
            return "reused"
        _atomic_write_json(self.paths.system_info_file, expected)
        return "created" if current is None else "updated"

    def _register_project(self) -> tuple[str, str]:
        current = _read_json_object(self.paths.registration_file)
        current_id = current.get("project_id") if current else None
        current_location = current.get("project_location") if current else None
        valid_id = False
        if current and current.get("schema_version") == 1 and isinstance(current_id, str):
            try:
                valid_id = str(uuid.UUID(current_id)) == current_id.casefold()
            except (ValueError, AttributeError):
                valid_id = False

        location = str(self.paths.project_root)
        windows = self.context.execution_os == "windows"
        same_location = (
            isinstance(current_location, str)
            and _location_key(current_location, windows=windows)
            == _location_key(location, windows=windows)
        )
        if valid_id and same_location:
            return current_id, "reused"

        project_id = str(uuid.uuid4())
        payload = {
            "schema_version": 1,
            "project_id": project_id,
            "project_location": location,
        }
        _atomic_write_json(self.paths.registration_file, payload)
        return project_id, "created" if current is None else "updated"

    def run(self) -> IdentitySetupResult:
        """Refresh stale host identity and project registration, preserving valid IDs."""
        try:
            system_action = self._update_system_info()
            project_id, registration_action = self._register_project()
            registration = _read_json_object(self.paths.registration_file)
            if not registration or registration.get("project_id") != project_id:
                raise IdentitySetupError("Project registration failed its read-back validation.")
            if _location_key(str(registration.get("project_location", "")),
                             windows=self.context.execution_os == "windows") != _location_key(
                                 str(self.paths.project_root),
                                 windows=self.context.execution_os == "windows"):
                raise IdentitySetupError("Project registration location failed its read-back validation.")
            return IdentitySetupResult(
                project_id=project_id,
                project_location=str(self.paths.project_root),
                registration_action=registration_action,
                system_info_action=system_action,
                system_info=self.expected_system_info,
            )
        except IdentitySetupError:
            raise
        except (OSError, ValueError, TypeError) as exc:
            raise IdentitySetupError(f"Project identity setup failed: {exc}") from exc
