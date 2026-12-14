"""Tests for Python-owned runtime preparation."""
from __future__ import annotations

import unittest
from pathlib import Path

from core.control_center.runtime.manager import RuntimeManager
from core.control_center.runtime.preparation import RuntimePreparer, RuntimePreparationError


ROOT = Path(__file__).resolve().parents[3]


class RuntimePreparerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manager = RuntimeManager(ROOT)
        self.preparer = RuntimePreparer(self.manager)

    def test_manifest_selects_exact_platform_artifact(self) -> None:
        record = self.preparer.manifest
        self.assertTrue(record["url"].startswith("https://github.com/astral-sh/uv/releases/"))
        self.assertEqual(len(record["sha256"]), 64)
        expected_archive = "zip" if self.manager.platform.system == "windows" else "tar.gz"
        expected_executable = "uv.exe" if self.manager.platform.system == "windows" else "uv"
        self.assertEqual(record["archive"], expected_archive)
        self.assertEqual(record["executable"], expected_executable)

    def test_manifest_rejects_unsupported_platform_artifact(self) -> None:
        original = self.manager.context
        from core.control_center.platform import PlatformContext
        self.manager.context = PlatformContext("freebsd", "x86_64", False, None, None)
        # The adapter is fixed at manager construction; platform record lookup must
        # still reject a platform that has no manifest entry.
        self.manager.platform = type(self.manager.platform)(
            system="linux", architecture="riscv64", platform_key="linux-riscv64",
            scripts_directory="bin", python_executable="python", uv_executable="uv"
        )
        with self.assertRaises(RuntimePreparationError):
            _ = self.preparer.manifest
        self.manager.context = original

    def test_dependency_lock_is_project_local_and_present(self) -> None:
        lock = self.preparer.lock_path
        self.assertTrue(lock.is_file())
        self.assertTrue(lock.is_relative_to(self.manager.paths.runtime_root))

    def test_venv_paths_follow_platform_conventions(self) -> None:
        expected = (
            self.manager.paths.environment_root
            / ".venv"
            / self.manager.platform.scripts_directory
            / self.manager.platform.python_executable
        )
        self.assertEqual(self.preparer.venv_python, expected)

    def test_current_managed_python_is_verified(self) -> None:
        action, python = self.preparer.ensure_managed_python()
        self.assertEqual(action, "reused")
        self.assertTrue(python.is_relative_to(self.manager.paths.python_root))
        self.assertEqual(self.manager.probe_python(python).version, self.manager.python_version)

    def test_current_uv_is_verified(self) -> None:
        action = self.preparer.ensure_uv()
        self.assertEqual(action, "reused")

    def test_existing_venv_validation_is_read_only(self) -> None:
        before = self.preparer.venv_python.stat().st_mtime_ns
        self.assertTrue(self.preparer._validate_venv(self.preparer.venv_python))
        after = self.preparer.venv_python.stat().st_mtime_ns
        self.assertEqual(before, after)

    def test_prepare_reuses_the_current_complete_environment(self) -> None:
        result = self.preparer.prepare()
        self.assertEqual(result.uv_action, "reused")
        self.assertEqual(result.python_action, "reused")
        self.assertEqual(result.venv_action, "reused")
        self.assertEqual(result.dependency_action, "reused")
        self.assertTrue(result.state_file.is_file())
        self.assertTrue(self.preparer._validate_venv(result.venv_python))


if __name__ == "__main__":
    unittest.main()
