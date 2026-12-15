"""Parent controller for the staged QuantVex update workflow."""
from __future__ import annotations

from collections.abc import Callable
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


def run_main_update(
    main: MainCheckResult,
    project_root: Path,
    *,
    progress: Callable[[str], None] | None = None,
) -> MainUpdateResult:
    """Download, validate, apply, and verify one exact public Main commit.

    Pre-update backups are intentionally omitted for this initial implementation.
    If application or post-update verification fails, the project may require
    manual repair; callers must report that limitation clearly.
    """
    if progress:
        progress("Downloading the exact Main commit into the project temp folder...")
    downloaded = download_selected_main(main, project_root)
    if progress:
        progress("Verifying the downloaded source and preparing staged replacements...")
    from .backup_manager import run_backup_placeholder
    run_backup_placeholder(progress)
    installed = install_main_update(downloaded, project_root, progress=progress)
    if progress:
        progress("Reconciling the updated Python runtime and application dependencies...")
    from core.control_center.setup.orchestrator import SetupOrchestrator
    SetupOrchestrator(project_root, progress=progress).run()
    if progress:
        progress("Running post-update environment and application verification...")
    verification = verify_updated_installation(project_root)

    from .revision_state import load_revision_state, write_revision_state

    previous = load_revision_state(project_root)
    from .revision_state import MAIN_EXCLUDED_PATHS

    installed_hashes = {
        relative: digest
        for relative, digest in downloaded.file_hashes.items()
        if relative not in MAIN_EXCLUDED_PATHS
    }
    if previous is not None:
        for relative in installed.preserved_local_files:
            if relative in previous["files"]:
                installed_hashes[relative] = previous["files"][relative]
            else:
                installed_hashes.pop(relative, None)
    else:
        for relative in installed.preserved_local_files:
            installed_hashes.pop(relative, None)
    write_revision_state(project_root, downloaded.commit, installed_hashes)

    return MainUpdateResult(
        downloaded=downloaded,
        installed=installed,
        verification=verification,
    )


def run_full_update() -> None:
    """Reserved for the complete staged update transaction."""
    raise NotImplementedError(
        "The complete update transaction is not available yet. The public CLI currently performs read-only channel and version discovery only."
    )
