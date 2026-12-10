"""Tests for the Python-owned environment lifecycle."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from application.control_center.core.cli import main as cli


class PlatformKeyTests(unittest.TestCase):
    def test_windows_amd64_uses_manifest_platform_name(self) -> None:
        with patch.object(cli.platform, "system", return_value="Windows"), patch.object(
            cli.platform, "machine", return_value="AMD64"
        ):
            self.assertEqual(cli.platform_key(), "windows-x86_64")

    def test_macos_arm64_uses_manifest_platform_name(self) -> None:
        with patch.object(cli.platform, "system", return_value="Darwin"), patch.object(
            cli.platform, "machine", return_value="arm64"
        ):
            self.assertEqual(cli.platform_key(), "macos-arm64")


class PythonOwnedSetupTests(unittest.TestCase):
    def test_setup_syncs_with_project_uv_without_native_bootstrap(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            python = root / "venv-python"
            uv = root / "uv"
            lock = root / "requirements.lock"
            state = root / "state" / "environment.json"
            for path in (python, uv, lock):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()

            manifest = {"python_version": "3.14.10", "uv_version": "0.13.12"}
            results = [
                CompletedProcess([], 0, "3.14.10\n", ""),
                CompletedProcess([], 0, "uv 0.13.12\n", ""),
                CompletedProcess([], 0, "Dependencies synchronized.\n", ""),
            ]
            with patch.object(
                cli, "paths",
                return_value={"python": python, "uv": uv, "lock": lock},
            ), patch.object(cli, "STATE_FILE", state), patch.object(
                cli, "load_manifest", return_value=manifest
            ), patch.object(
                cli, "load_project_registration",
                return_value={"project_id": "00000000-0000-0000-0000-000000000001", "project_location": str(cli.ROOT)},
            ), patch.object(
                cli, "load_version",
                return_value={"version": "0.0.1-alpha.1"},
            ), patch.object(cli, "run_command", side_effect=results) as run:
                self.assertEqual(cli.run_setup(), 0)

            self.assertEqual(run.call_count, 3)
            self.assertEqual(run.call_args_list[2].args[0][1:3], ["pip", "sync"])
            self.assertTrue(state.is_file())
            saved = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(saved["python_version"], "3.14.10")
            self.assertEqual(saved["uv_version"], "0.13.12")

    def test_setup_refuses_to_run_without_project_venv(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch.object(
                cli, "paths",
                return_value={
                    "python": root / "missing-python",
                    "uv": root / "uv",
                    "lock": root / "requirements.lock",
                },
            ), patch.object(cli, "run_command") as run:
                self.assertEqual(cli.run_setup(), 2)
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class ProjectIsolationTests(unittest.TestCase):
    def test_uv_and_temporary_paths_are_project_local(self) -> None:
        environment = cli.local_uv_environment()
        expected = {
            "UV_CACHE_DIR": cli.ENV / "packages" / "cache",
            "UV_PYTHON_CACHE_DIR": cli.ENV / "packages" / "python-cache",
            "UV_PYTHON_INSTALL_DIR": cli.ENV / "python",
            "TMPDIR": cli.ENV / "temp",
            "TMP": cli.ENV / "temp",
            "TEMP": cli.ENV / "temp",
        }
        for key, path in expected.items():
            self.assertEqual(Path(environment[key]), path)
            self.assertTrue(path.is_relative_to(cli.ROOT))
        self.assertEqual(environment["UV_PYTHON_PREFERENCE"], "only-managed")
        self.assertEqual(environment["UV_NO_CONFIG"], "1")
        self.assertEqual(environment["UV_NO_SYSTEM_CONFIG"], "1")
