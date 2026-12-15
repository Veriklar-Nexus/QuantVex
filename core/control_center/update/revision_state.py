"""Persistent identity and file baseline for applied Main updates."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from .hashing import sha256_file

STATE_RELATIVE = Path("data/registration/main_revision.json")
# Product version metadata belongs to published releases, never to Main revisions.
MAIN_EXCLUDED_PATHS = frozenset({"core/control_center/app/version.json"})


class RevisionStateError(RuntimeError):
    """Raised when the installed Main revision state is invalid."""


def state_path(project_root: Path) -> Path:
    return Path(project_root) / STATE_RELATIVE


def load_revision_state(project_root: Path) -> dict[str, Any] | None:
    path = state_path(project_root)
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RevisionStateError("The installed Main revision record is unreadable.") from exc
    if (
        not isinstance(value, dict)
        or value.get("schema_version") != 1
        or value.get("product") != "QuantVex"
        or not isinstance(value.get("commit"), str)
        or not re.fullmatch(r"[0-9a-f]{40}", value["commit"])
        or not isinstance(value.get("files"), dict)
    ):
        raise RevisionStateError("The installed Main revision record is invalid.")
    for name, digest in value["files"].items():
        if (
            not isinstance(name, str)
            or not name
            or name.startswith(("/", "\\"))
            or PurePosixPath(name).is_absolute()
            or PureWindowsPath(name).drive
            or any(part in {"", ".", ".."} for part in PurePosixPath(name).parts)
            or not isinstance(digest, str)
            or len(digest) != 64
            or any(ch not in "0123456789abcdef" for ch in digest)
        ):
            raise RevisionStateError("The installed Main revision file inventory is invalid.")
    return value


def _git_paths(root: Path, *, untracked: bool = False) -> set[str]:
    args = ["git", "-C", str(root), "ls-files", "-z"]
    if untracked:
        args.extend(["--others", "--exclude-standard"])
    try:
        result = subprocess.run(args, capture_output=True, timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RevisionStateError("Could not inspect the installed Git checkout.") from exc
    if result.returncode:
        raise RevisionStateError("Could not inspect the installed Git checkout.")
    return {item.decode("utf-8", "surrogateescape").replace("\\", "/") for item in result.stdout.split(b"\0") if item}


def local_changes(project_root: Path, baseline: dict[str, Any] | None) -> set[str]:
    root = Path(project_root)
    if baseline is None:
        try:
            result = subprocess.run(
                ["git", "-C", str(root), "status", "--porcelain", "-z", "--untracked-files=all"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=15, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RevisionStateError("Could not inspect local developer changes; refusing to install.") from exc
        if result.returncode:
            raise RevisionStateError("Could not inspect local developer changes; refusing to install.")
        changed = set()
        for record in result.stdout.split("\0"):
            if record and len(record) >= 4 and record[3:]:
                relative = record[3:].replace("\\", "/")
                if relative not in MAIN_EXCLUDED_PATHS:
                    changed.add(relative)
        return changed

    changed: set[str] = set()
    for relative, expected in baseline["files"].items():
        if relative in MAIN_EXCLUDED_PATHS:
            continue
        path = root.joinpath(*relative.split("/"))
        if not path.is_file():
            changed.add(relative)
            continue
        try:
            digest = sha256_file(path)
        except OSError as exc:
            raise RevisionStateError(f"Could not inspect locally installed file {relative}.") from exc
        if digest != expected:
            changed.add(relative)

    # New tracked or untracked files that are not part of the installed
    # baseline must not be overwritten by an incoming snapshot.
    for relative in _git_paths(root) | _git_paths(root, untracked=True):
        if relative not in baseline["files"] and relative not in MAIN_EXCLUDED_PATHS:
            changed.add(relative)
    return changed


def write_revision_state(project_root: Path, commit: str, files: dict[str, str]) -> None:
    root = Path(project_root).resolve(strict=True)
    target = state_path(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "product": "QuantVex",
        "commit": commit,
        "files": dict(sorted((name, digest) for name, digest in files.items() if name not in MAIN_EXCLUDED_PATHS)),
    }
    temporary = target.with_name(target.name + f".{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, target)
    except OSError as exc:
        temporary.unlink(missing_ok=True)
        raise RevisionStateError("Could not save the installed Main revision record.") from exc
