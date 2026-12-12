"""Offline tests for the Main update orchestration sequence."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core.control_center.update import orchestrator


class MainUpdateOrchestrationTests(unittest.TestCase):
    def test_runs_download_install_verify_then_records_installed_revision(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            downloaded = SimpleNamespace(
                commit="b" * 40,
                staging_directory=root / "essentials/runtime/temp/update/main/stage",
                file_hashes={"core/app.py": "c" * 64},
            )
            installed = SimpleNamespace(installed_files=1, preserved_local_files=())
            verified = SimpleNamespace(product_version="0.0.3")
            main = SimpleNamespace(status="available")
            with (
                patch.object(orchestrator, "download_selected_main", return_value=downloaded) as download,
                patch.object(orchestrator, "install_main_update", return_value=installed) as install,
                patch.object(orchestrator, "verify_updated_installation", return_value=verified) as verify,
                patch("core.control_center.update.revision_state.load_revision_state", return_value=None),
                patch("core.control_center.update.revision_state.write_revision_state") as write_state,
            ):
                result = orchestrator.run_main_update(main, root)
            download.assert_called_once_with(main, root)
            install.assert_called_once_with(downloaded, root, progress=None)
            verify.assert_called_once_with(root)
            write_state.assert_called_once_with(root, "b" * 40, {"core/app.py": "c" * 64})
            self.assertIs(result.downloaded, downloaded)
            self.assertIs(result.installed, installed)
            self.assertIs(result.verification, verified)


if __name__ == "__main__":
    unittest.main()
