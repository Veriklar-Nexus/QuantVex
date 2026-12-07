"""Shared installation identity for lifecycle operations.

Setup, Start, Doctor, Update, Repair, and Backup consume the same context so
installation type and expected source identity are interpreted consistently.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from installation.manifest import manifest_path, read_manifest


@dataclass(frozen=True, slots=True)
class InstallationContext:
    """Resolved identity and paths for one QuantVex installation."""

    layout: dict[str, Path]
    installation_type: str
    commit_id: str | None
    version: str | None
    channel: str
    manifest_exists: bool

    @property
    def is_developer(self) -> bool:
        return self.installation_type == "dev"

    @property
    def is_user(self) -> bool:
        return self.installation_type == "user"

    @property
    def root(self) -> Path:
        return self.layout["root"]


def _manifest_identity(payload: dict[str, Any]) -> dict[str, Any]:
    installation = payload["installation"]
    commit_id = installation.get("commit_id")
    if not isinstance(commit_id, str) or len(commit_id) != 40:
        commit_id = None
    version = installation.get("version")
    if not isinstance(version, str) or not version or version == "unknown":
        version = None
    return {
        "installation_type": installation["type"],
        "commit_id": commit_id,
        "version": version,
        "channel": installation["channel"],
    }


def load_installation_context(layout: dict[str, Path]) -> InstallationContext:
    """Load persisted identity, or detect the profile for a first-time setup.

    On first run, the presence of the project-root dev/ directory determines
    the profile. Once a manifest exists, its recorded profile is authoritative.
    A commit is not assumed or invented before source verification.
    """
    path = manifest_path(layout)
    if path.is_file():
        identity = _manifest_identity(read_manifest(layout))
        manifest_exists = True
    else:
        development = layout.get("dev_root", layout["root"] / "dev").is_dir()
        identity = {
            "installation_type": "dev" if development else "user",
            "commit_id": None,
            "version": None,
            "channel": "main" if development else "release",
        }
        manifest_exists = False

    return InstallationContext(
        layout=layout,
        **identity,
        manifest_exists=manifest_exists,
    )
