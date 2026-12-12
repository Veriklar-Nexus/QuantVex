"""Parent controller for the staged QuantVex update workflow."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .download_manager import DownloadedRelease, download_release
from .main_checker import MainCheckResult, check_latest_main
from .main_download_manager import DownloadedMain, download_main_snapshot
from .post_update_verifier import VerificationResult, verify_updated_installation
from .release_checker import ReleaseCheckResult, check_latest_release
from .update_installer import InstallResult, install_main_update


@dataclass(frozen=True)
class UpdateCheck:
    release: ReleaseCheckResult


@dataclass(frozen=True)
class MainUpdateCheck:
    main: MainCheckResult


@dataclass(frozen=True)
class MainUpdateResult:
    downloaded: DownloadedMain
    installed: InstallResult
    verification: VerificationResult


def check_for_main_updates(project_root: Path) -> MainUpdateCheck:
    return MainUpdateCheck(main=check_latest_main(project_root))


def check_for_updates(current_version: str) -> UpdateCheck:
    return UpdateCheck(release=check_latest_release(current_version))


def download_selected_release(
    release: ReleaseCheckResult,
    project_root: Path,
    *,
    platform_key: str | None = None,
) -> DownloadedRelease:
    return download_release(release, project_root, platform_key=platform_key)


def download_selected_main(main: MainCheckResult, project_root: Path) -> DownloadedMain:
    return download_main_snapshot(main, project_root)


def run_main_update(main: MainCheckResult, project_root: Path) -> MainUpdateResult:
    """Download, validate, install and verify Main; backup is intentionally bypassed for now."""
    downloaded = download_selected_main(main, project_root)
    installed = install_main_update(downloaded, project_root)
    verification = verify_updated_installation(project_root)
    return MainUpdateResult(downloaded, installed, verification)


def run_full_update() -> None:
    """Reserved until backup/recovery and the Release installer are implemented."""
    raise NotImplementedError(
        "The complete cross-channel update workflow is not available yet. Main update installation is implemented in temporary no-backup mode."
    )
