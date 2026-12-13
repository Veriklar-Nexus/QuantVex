"""Reusable, read-only QuantVex validators.

Validators report facts only. Callers such as Setup, Doctor, Status, and Start
own all repair, orchestration, and user-facing policy.
"""
from __future__ import annotations

import json
import re
import uuid
from importlib import metadata
from pathlib import Path
from typing import Any


def validate_json_object(path: Path) -> tuple[bool, dict[str, Any] | None, str]:
    """Load a JSON object without changing the file."""
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return False, None, f"Required file is missing: {path.name}."
    except (OSError, json.JSONDecodeError) as exc:
        return False, None, f"Cannot read valid JSON from {path.name}: {exc}"
    if not isinstance(value, dict):
        return False, None, f"{path.name} must contain a JSON object."
    return True, value, ""


def validate_project_registration(path: Path, project_root: Path) -> tuple[bool, dict[str, Any] | None, str]:
    """Validate registration identity and its current absolute project location."""
    ok, registration, reason = validate_json_object(path)
    if not ok or registration is None:
        return False, None, reason
    try:
        uuid.UUID(registration.get("project_id"))
    except (ValueError, TypeError, AttributeError):
        return False, None, "Project registration UUID is invalid."
    location = registration.get("project_location")
    if registration.get("schema_version") != 1 or not isinstance(location, str) or not location:
        return False, None, "Project registration is invalid."
    try:
        if Path(location).resolve() != project_root.resolve():
            return False, None, "Project registration belongs to a different project location."
    except OSError as exc:
        return False, None, f"Project registration location cannot be resolved: {exc}"
    return True, registration, ""


def validate_system_info(
    path: Path, *, expected_os: str, expected_architecture: str,
    expected_platform: str, expected_execution_environment: str,
) -> tuple[bool, dict[str, Any] | None, str]:
    """Validate saved system identification against the current host."""
    ok, saved, reason = validate_json_object(path)
    if not ok or saved is None:
        return False, None, reason
    data = saved.get("data")
    if not isinstance(data, dict):
        return False, None, "Saved system identification is incomplete."
    valid = (
        saved.get("schema_version") == 1
        and saved.get("status") == "success"
        and saved.get("stage") == "system_detection"
        and data.get("os") == expected_os
        and data.get("architecture") == expected_architecture
        and data.get("platform") == expected_platform
        and data.get("execution_environment") == expected_execution_environment
    )
    if not valid:
        return False, saved, "Saved system identification does not match the current host."
    return True, saved, ""


def validate_environment_manifest(path: Path) -> tuple[bool, dict[str, Any] | None, str]:
    """Validate the pinned runtime manifest required by environment setup."""
    ok, manifest, reason = validate_json_object(path)
    if not ok or manifest is None:
        return False, None, reason
    if not manifest.get("python_version") or not manifest.get("uv_version"):
        return False, manifest, "The pinned environment manifest is incomplete."
    return True, manifest, ""


def validate_locked_packages(lock: Path, package_metadata=metadata) -> tuple[bool, str]:
    """Check exact package pins against the active interpreter's installed metadata."""
    try:
        lines = lock.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return False, "The dependency lockfile cannot be read."
    for line_number, line in enumerate(lines, start=1):
        requirement_text = line.strip()
        if not requirement_text or requirement_text.startswith(("#", "-")):
            continue
        match = re.fullmatch(
            r"([A-Za-z0-9][A-Za-z0-9_.-]*(?:\[[A-Za-z0-9][A-Za-z0-9_.-]*(?:,[A-Za-z0-9][A-Za-z0-9_.-]*)*\])?)"
            r"\s*==\s*([^\s;]+)(?:\s*;\s*.+)?",
            requirement_text,
        )
        if match is None or "*" in match.group(2):
            return False, f"Invalid package pin on lockfile line {line_number}: {requirement_text}"
        package = match.group(1).split("[", 1)[0]
        expected = match.group(2)
        try:
            actual = package_metadata.version(package)
        except package_metadata.PackageNotFoundError:
            return False, f"Required package '{package}' is missing."
        if actual != expected:
            return False, f"Required package '{package}' has version {actual}; expected {expected}."
    return True, ""


def validate_environment_state(
    state_path: Path, *, expected_project_id: str, project_root: Path,
    expected_platform: str, expected_product_version: str,
    expected_python_version: str, expected_uv_version: str,
    lock_path: Path, expected_venv: str, expected_lockfile: str,
) -> tuple[bool, dict[str, Any] | None, str]:
    """Validate the persisted environment verification record."""
    ok, state, reason = validate_json_object(state_path)
    if not ok or state is None:
        return False, None, reason
    try:
        stat = lock_path.stat()
    except OSError:
        return False, state, "The dependency lockfile is missing or inaccessible."
    valid = (
        state.get("schema_version") == 2
        and state.get("project_id") == expected_project_id
        and Path(state.get("project_root", "")).resolve() == project_root.resolve()
        and state.get("platform") == expected_platform
        and state.get("product_version") == expected_product_version
        and state.get("python_version") == expected_python_version
        and state.get("uv_version") == expected_uv_version
        and state.get("venv") == expected_venv
        and state.get("lockfile") == expected_lockfile
        and state.get("lockfile_size") == stat.st_size
        and state.get("lockfile_mtime") == int(stat.st_mtime)
    )
    if not valid:
        return False, state, "Environment verification record does not match the current project configuration."
    return True, state, ""
