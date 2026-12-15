"""Offline safety tests for the Main update installer."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from core.control_center.update.main_download_manager import DownloadedMain
from core.control_center.update.update_installer import (
    UpdateInstallError,
    install_main_update,
)


class MainUpdateInstallerTests(unittest.TestCase):
    def test_applies_verified_files_and_defers_runtime_sync_to_setup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            local_version = root / "core/control_center/app/version.json"
            local_version.parent.mkdir(parents=True, exist_ok=True)
            local_version.write_text(json.dumps({
                "schema_version": 1, "product": "QuantVex", "version": "0.0.3-alpha1",
                "release_stage": "alpha", "channel": "alpha",
            }), encoding="utf-8")
            staging = root / "essentials/runtime/temp/update/main/stage"
            source = staging / "source"
            files = {
                "core/control_center/core/cli/main.py": b"new cli source",
                "core/control_center/app/version.json": json.dumps({
                    "product": "QuantVex", "version": "0.0.3"
                }).encode("utf-8"),
                "essentials/runtime/manifests/bootstrap_manifest.json": json.dumps({
                    "python_version": "3.14.10",
                    "uv_version": "0.9.0",
                    "dependency_lock": "manifests/application-requirements.lock",
                }).encode("utf-8"),
                "essentials/runtime/manifests/application-requirements.lock": b"package==1.0.0\n",
            }
            for relative, content in files.items():
                target = source / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            old_cli = root / "core/control_center/core/cli/main.py"
            old_cli.parent.mkdir(parents=True, exist_ok=True)
            old_cli.write_text("old cli source", encoding="utf-8")
            (root / "essentials/runtime/tools/uv").mkdir(parents=True)
            (root / "essentials/runtime/tools/uv/uv.exe").write_bytes(b"uv")
            (root / "essentials/runtime/environment/.venv/Scripts").mkdir(parents=True)
            (root / "essentials/runtime/environment/.venv/Scripts/python.exe").write_bytes(b"python")
            hashes = {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}
            download = DownloadedMain(
                commit="b" * 40,
                commit_url="https://github.com/Veriklar-Nexus/QuantVex/commit/" + "b" * 40,
                staging_directory=staging,
                source_directory=source,
                archive_path=staging / "main-source.zip",
                sha256="c" * 64,
                size=100,
                file_count=len(files),
                file_hashes=hashes,
            )
            with (
                patch("core.control_center.update.update_installer._validate_pins", return_value=("3.14.10", "0.9.0", source / "lock")),
                patch("core.control_center.update.revision_state.load_revision_state", return_value=None),
                patch("core.control_center.update.revision_state.local_changes", return_value=set()),
                patch("core.control_center.update.update_installer.subprocess.run", return_value=Mock(returncode=0, stdout="", stderr="")) as sync,
            ):
                result = install_main_update(download, root)
            self.assertEqual(old_cli.read_text(encoding="utf-8"), "new cli source")
            self.assertEqual(result.installed_files, len(files) - 1)
            self.assertIn("core/control_center/app/version.json", result.preserved_local_files)
            self.assertEqual(json.loads(local_version.read_text(encoding="utf-8"))["version"], "0.0.3-alpha1")
            self.assertFalse(result.package_sync_performed)
            self.assertFalse((root / "backup").exists())

    def test_refuses_staged_source_changed_after_download_verification(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            staging = root / "essentials/runtime/temp/update/main/stage"
            source = staging / "source"
            entry = source / "core/control_center/core/cli/main.py"
            entry.parent.mkdir(parents=True)
            entry.write_text("changed after download", encoding="utf-8")
            download = DownloadedMain(
                commit="b" * 40,
                commit_url="https://github.com/Veriklar-Nexus/QuantVex/commit/" + "b" * 40,
                staging_directory=staging,
                source_directory=source,
                archive_path=staging / "main-source.zip",
                sha256="c" * 64,
                size=100,
                file_count=1,
                file_hashes={"core/control_center/core/cli/main.py": "0" * 64},
            )
            with self.assertRaisesRegex(UpdateInstallError, "changed after download verification"):
                install_main_update(download, root)
            self.assertEqual(entry.read_text(encoding="utf-8"), "changed after download")


if __name__ == "__main__":
    unittest.main()
