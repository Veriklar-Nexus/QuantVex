"""Tests for the QuantVex command gates and environment lifecycle."""
from __future__ import annotations

import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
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


class CommandGateTests(unittest.TestCase):
    def test_setup_help_and_doctor_are_recognized_commands(self) -> None:
        self.assertTrue({"setup", "help", "doctor"}.issubset(set(cli.VALID_COMMANDS)))

    def test_start_uses_basic_session_check_without_full_inspection(self) -> None:
        with patch.object(cli, "check_session_environment", return_value=(False, "relocated")) as check, patch.object(
            cli, "inspect", side_effect=AssertionError("start must not run full diagnostics")
        ):
            output = StringIO()
            with redirect_stdout(output):
                result = cli.start_quantvex()
        self.assertEqual(result, 2)
        check.assert_called_once()
        self.assertIn("quantvex doctor", output.getvalue())

    def test_unrecognized_command_is_rejected_before_dispatch(self) -> None:
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output), patch.object(cli, "run_setup") as setup:
            result = cli.main(["not-a-command"])
        self.assertEqual(result, 2)
        setup.assert_not_called()
        self.assertIn("couldn't recognize", output.getvalue())

    def test_session_guard_rejects_stale_project_registration(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            state_file = Path(temporary) / "environment.json"
            state_file.write_text("{}", encoding="utf-8")
            with patch.object(cli, "STATE_FILE", state_file), patch.object(
                cli, "load_project_registration", side_effect=ValueError("relocated")
            ):
                ready, reason = cli.check_session_environment()
        self.assertFalse(ready)
        self.assertIn("registration", reason)


class SetupGateTests(unittest.TestCase):
    def test_setup_confirms_native_bootstrap_result_without_resyncing(self) -> None:
        with patch.object(cli, "check_session_environment", return_value=(True, "")) as check, patch.object(
            cli, "run_command", side_effect=AssertionError("setup must not duplicate native bootstrap sync")
        ):
            output = StringIO()
            with redirect_stdout(output):
                result = cli.run_setup()
        self.assertEqual(result, 0)
        check.assert_called_once()
        self.assertIn("QuantVex is ready", output.getvalue())

    def test_setup_reports_failed_verification(self) -> None:
        with patch.object(cli, "check_session_environment", return_value=(False, "registration mismatch")):
            output = StringIO()
            with redirect_stdout(output):
                result = cli.run_setup()
        self.assertEqual(result, 2)
        self.assertIn("quantvex doctor", output.getvalue())


class StatusTests(unittest.TestCase):
    def test_status_returns_nonzero_when_any_check_fails(self) -> None:
        with patch.object(cli, "inspect", return_value=([("registration", False, "missing")], None)):
            with redirect_stdout(StringIO()):
                self.assertEqual(cli.show_status(), 2)

    def test_status_includes_the_same_readiness_gate_used_by_start(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            locations = {
                "python": root / "missing-python",
                "uv": root / "missing-uv",
                "lock": root / "missing-lock",
            }
            with patch.object(cli, "check_session_environment", return_value=(False, "pinned package mismatch")), patch.object(
                cli, "load_manifest", side_effect=OSError("manifest missing")
            ), patch.object(cli, "paths", return_value=locations), patch.object(
                cli, "STATE_FILE", root / "missing-state.json"
            ):
                checks, _ = cli.inspect()
        shared_check = next(item for item in checks if item[0] == "Environment and pinned package readiness")
        self.assertFalse(shared_check[1])
        self.assertEqual(shared_check[2], "pinned package mismatch")

    def test_locked_package_versions_accept_post_release_suffix(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            lock = Path(temporary) / "requirements.lock"
            lock.write_text("samplepkg==1.0.post1\n", encoding="utf-8")
            with patch.object(cli.metadata, "version", return_value="1.0.post1"):
                ready, reason = cli.check_locked_packages(lock)
        self.assertTrue(ready, reason)

    def test_startup_guard_detects_missing_locked_package(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            lock = Path(temporary) / "requirements.lock"
            lock.write_text("pip==26.3\n", encoding="utf-8")
            with patch.object(cli.metadata, "version", side_effect=cli.metadata.PackageNotFoundError):
                ready, reason = cli.check_locked_packages(lock)
        self.assertFalse(ready)
        self.assertIn("pip", reason)


class ProjectIsolationTests(unittest.TestCase):
    def test_uv_and_temporary_paths_are_project_local(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            temporary_root = Path(temporary)
            temporary_env = temporary_root / "application" / "environment"
            with patch.object(cli, "ENV", temporary_env):
                environment = cli.local_uv_environment()
            expected = {
                "UV_CACHE_DIR": temporary_env / "packages" / "cache",
                "UV_PYTHON_CACHE_DIR": temporary_env / "packages" / "python-cache",
                "UV_PYTHON_INSTALL_DIR": temporary_env / "python",
                "TMPDIR": temporary_env / "temp",
                "TMP": temporary_env / "temp",
                "TEMP": temporary_env / "temp",
            }
            for key, path in expected.items():
                self.assertEqual(Path(environment[key]), path)
                self.assertTrue(path.is_relative_to(temporary_root))
            self.assertEqual(environment["UV_PYTHON_PREFERENCE"], "only-managed")
            self.assertEqual(environment["UV_NO_CONFIG"], "1")
            self.assertEqual(environment["UV_NO_SYSTEM_CONFIG"], "1")


if __name__ == "__main__":
    unittest.main()
