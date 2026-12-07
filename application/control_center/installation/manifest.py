"""Persistent installation identity and capability manifest."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
VALID_TYPES = {"user", "dev"}
VALID_CHANNELS = {"release", "main"}


def manifest_path(layout: dict[str, Path]) -> Path:
    registration = layout.get("registration")
    if registration is None:
        data_root = layout.get("data_root", layout["root"] / "data")
        registration = data_root / "registration"
    return registration / "installation.json"


def _git_commit(root: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    commit = result.stdout.strip()
    return commit if result.returncode == 0 and len(commit) == 40 else None


def read_manifest(layout: dict[str, Path]) -> dict[str, Any]:
    path = manifest_path(layout)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("The QuantVex installation manifest is unreadable.") from exc
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
        raise RuntimeError(
            "The QuantVex installation manifest has an unsupported format."
        )
    installation = payload.get("installation")
    if not isinstance(installation, dict):
        raise RuntimeError("The QuantVex installation manifest is incomplete.")
    if installation.get("type") not in VALID_TYPES:
        raise RuntimeError("The installation type in the manifest is invalid.")
    if installation.get("channel") not in VALID_CHANNELS:
        raise RuntimeError("The update channel in the manifest is invalid.")
    return payload


def build_manifest(
    layout: dict[str, Path],
    *,
    installation_type: str | None = None,
    channel: str | None = None,
    commit_id: str | None = None,
    version: str | None = None,
) -> dict[str, Any]:
    if installation_type is None:
        dev_root = layout.get("dev_root", layout["root"] / "dev")
        installation_type = "dev" if dev_root.is_dir() else "user"
    if installation_type not in VALID_TYPES:
        raise ValueError("installation_type must be 'user' or 'dev'")

    previous = read_manifest(layout) if manifest_path(layout).is_file() else {}
    previous_installation = previous.get("installation", {})
    default_channel = "main" if installation_type == "dev" else "release"
    channel = channel or previous_installation.get("channel") or default_channel
    if channel not in VALID_CHANNELS:
        channel = "release"
    if commit_id is None:
        commit_id = previous_installation.get("commit_id")
    if not isinstance(commit_id, str) or len(commit_id) != 40:
        commit_id = None

    if version is None:
        version = previous_installation.get("version")
        if not version:
            policy_path = layout["environment"] / "manifests" / "update_manifest.json"
            try:
                policy = json.loads(policy_path.read_text(encoding="utf-8"))
                version = policy.get("release_version", "unknown")
            except (OSError, json.JSONDecodeError):
                version = "unknown"

    capabilities = {
        "user_diagnostics": True,
        "developer_diagnostics": installation_type == "dev",
        "development_tests": installation_type == "dev",
        "source_quality_checks": installation_type == "dev",
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "updated_at": datetime.now(UTC).isoformat(),
        "installation": {
            "type": installation_type,
            "version": str(version),
            "commit_id": commit_id,
            "channel": channel,
        },
        "capabilities": capabilities,
    }


def write_manifest(layout: dict[str, Path], payload: dict[str, Any]) -> None:
    path = manifest_path(layout)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def ensure_manifest(layout: dict[str, Path]) -> dict[str, Any]:
    existing = read_manifest(layout) if manifest_path(layout).is_file() else {}
    if existing:
        return existing
    created = build_manifest(layout)
    write_manifest(layout, created)
    return created
