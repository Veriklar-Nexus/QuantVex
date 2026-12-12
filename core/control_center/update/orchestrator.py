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
    """Reserved until the complete staged Main update transaction is implemented."""
    raise NotImplementedError(
        "Main update processing is intentionally disabled. The current CLI only identifies the selected channel and compares versions."
    )


def run_full_update() -> None:
    """Reserved for the complete staged update transaction."""
    raise NotImplementedError(
        "The complete update transaction is not available yet. The public CLI currently performs read-only channel and version discovery only."
    )
