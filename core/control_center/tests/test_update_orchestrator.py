"""Offline tests for the Main update orchestration sequence."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.control_center.update import orchestrator
from core.control_center.update.main_checker import MainCheckResult
from core.control_center.update.main_download_manager import DownloadedMain
from core.control_center.update.post_update_verifier import VerificationResult
from core.control_center.update.update_installer import InstallResult


class MainUpdateOrchestrationTests(unittest.TestCase):
    def test_runs_download_install_verify_then_records_installed_revision(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            downloaded = DownloadedMain(
                commit="b" * 40,
                commit_url="https://github.com/Veriklar-Nexus/QuantVex/commit/" + "b" * 40,
                staging_directory=root / "essentials/runtime/temp/update/main/stage",
                source_directory=root / "essentials/runtime/temp/update/main/stage/source",
                archive_path=root / "essentials/runtime/temp/update/main/stage/source.zip",
                sha256="d" * 64,
                size=128,
                file_count=2,
                file_hashes={
                    "core/app.py": "c" * 64,
                    "core/control_center/app/version.json": "e" * 64,
                },
            )
            installed = InstallResult(
                commit="b" * 40,
                installed_files=1,
                preserved_local_files=(),
                python_version="3.14.10",
                uv_version="0.9.0",
                package_sync_performed=True,
            )
            verified = VerificationResult(
                product_version="0.0.3",
                python_version="3.14.10",
                uv_version="0.9.0",
                package_check_passed=True,
            )
            main = MainCheckResult(
                status="available",
                current_commit="a" * 40,
                latest_commit="b" * 40,
                commit_url="https://github.com/Veriklar-Nexus/QuantVex/commit/" + "b" * 40,
                commit_message="Test Main update",
                committed_at=None,
                working_tree_dirty=False,
            )
            with (
                patch.object(orchestrator, "download_selected_main", return_value=downloaded) as download,
                patch.object(orchestrator, "install_main_update", return_value=installed) as install,
                patch.object(orchestrator, "verify_updated_installation", return_value=verified) as verify,
                patch("core.control_center.setup.orchestrator.SetupOrchestrator.run") as setup,
                patch("core.control_center.update.revision_state.load_revision_state", return_value=None),
                patch("core.control_center.update.revision_state.write_revision_state") as write_state,
            ):
                result = orchestrator.run_main_update(main, root)
            download.assert_called_once_with(main, root)
            install.assert_called_once_with(downloaded, root, progress=None)
            setup.assert_called_once()
            verify.assert_called_once_with(root)
            write_state.assert_called_once_with(root, "b" * 40, {"core/app.py": "c" * 64})
            self.assertIs(result.downloaded, downloaded)
            self.assertIs(result.installed, installed)
            self.assertIs(result.verification, verified)


if __name__ == "__main__":
    unittest.main()
