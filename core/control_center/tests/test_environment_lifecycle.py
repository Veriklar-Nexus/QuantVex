"""Tests for the QuantVex command gates and environment lifecycle."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from core.control_center.core.cli import main as cli
from core.control_center.validation import validators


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

    def test_saved_identity_os_name_mapping(self) -> None:
        for system, expected in (
            ("Windows", "windows"),
            ("Linux", "linux"),
            ("Darwin", "macos"),
            ("FreeBSD", ""),
        ):
            with self.subTest(system=system), patch.object(cli.platform, "system", return_value=system):
                self.assertEqual(cli.current_os_name(), expected)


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

    def test_check_awake_returns_the_consecutive_setup_greeting(self) -> None:
        with patch.object(cli, "check_session_environment", return_value=(True, "")):
            output = StringIO()
            with redirect_stdout(output):
                result = cli.main(["--check-awake"])
        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue(), "Hey! QuantVex is already set up.\n✓ Let's get to work!\n")

    def test_status_is_not_a_supported_public_command(self) -> None:
        self.assertNotIn("status", cli.VALID_COMMANDS)
        self.assertFalse(hasattr(cli, "show_status"))
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            result = cli.main(["status"])
        self.assertEqual(result, 2)
        self.assertIn("couldn't recognize", output.getvalue())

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

    def test_post_setup_doctor_reports_all_failed_validators_in_setup_category(self) -> None:
        checks = [
            ("Project registration", False, "private path detail"),
            ("Saved system identification", False, "host identity mismatch"),
            ("Project virtual environment", False, "private runtime path"),
            ("Pinned environment manifest", True, "internal manifest path"),
        ]
        with patch.object(cli, "inspect", return_value=(checks, None)) as inspect:
            output = StringIO()
            with redirect_stdout(output):
                result = cli.show_doctor()
        inspect.assert_called_once()
        self.assertEqual(result, 2)
        self.assertIn("✗ Setup", output.getvalue())
        self.assertIn("Project registration is missing, invalid, or belongs to another location.", output.getvalue())
        self.assertIn("Saved system identification is missing, invalid, or does not match this host.", output.getvalue())
        self.assertIn("The project Python environment is missing or does not match its pinned version.", output.getvalue())
        self.assertNotIn("private path detail", output.getvalue())
        self.assertNotIn("host identity mismatch", output.getvalue())
        self.assertNotIn("internal manifest path", output.getvalue())

    def test_post_setup_doctor_does_not_stop_after_registration_failure(self) -> None:
        checks = [
            ("Project registration", False, "registration invalid"),
            ("Pinned package versions", False, "sample-package==2.0 is missing"),
        ]
        with patch.object(cli, "inspect", return_value=(checks, None)):
            output = StringIO()
            with redirect_stdout(output):
                result = cli.show_doctor()
        self.assertEqual(result, 2)
        self.assertIn("Project registration is missing", output.getvalue())
        self.assertIn("sample-package==2.0 is missing", output.getvalue())

    def test_inspect_runs_package_checks_when_registration_and_host_identity_fail(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            python = root / "python.exe"
            uv = root / "uv.exe"
            lock = root / "requirements.lock"
            for path in (python, uv, lock):
                path.write_text("fixture", encoding="utf-8")
            command_results = [
                cli.subprocess.CompletedProcess([], 1, "dependency conflict", ""),
                cli.subprocess.CompletedProcess([], 0, "3.14.10\n", ""),
                cli.subprocess.CompletedProcess([], 0, "uv 0.9.0\n", ""),
            ]
            with patch.object(cli, "check_session_environment") as session_check, patch.object(
                cli, "load_manifest", return_value={"python_version": "3.14.10", "uv_version": "0.9.0"}
            ) as load_manifest, patch.object(
                cli, "load_project_registration", side_effect=ValueError("registration invalid")
            ) as load_registration, patch.object(
                cli, "validate_system_info", return_value=(False, None, "host identity mismatch")
            ), patch.object(cli, "paths", return_value={"python": python, "uv": uv, "lock": lock}), patch.object(
                cli, "check_locked_packages", return_value=(False, "sample-package==2.0 is missing")
            ), patch.object(cli, "run_command", side_effect=command_results) as run_command:
                checks, _ = cli.inspect()

        session_check.assert_not_called()
        load_manifest.assert_called_once()
        load_registration.assert_called_once()
        self.assertEqual(run_command.call_count, 3)
        results = {label: passed for label, passed, _ in checks}
        self.assertFalse(results["Project registration"])
        self.assertFalse(results["Saved system identification"])
        self.assertFalse(results["Pinned package versions"])
        self.assertFalse(results["Installed package consistency"])


class SetupGateTests(unittest.TestCase):
    def test_setup_runs_python_orchestrator_and_verifies_application_environment(self) -> None:
        completed = cli.subprocess.CompletedProcess([], 0, "", "")
        with patch("core.control_center.setup.orchestrator.SetupOrchestrator.run") as setup, patch.object(
            cli.subprocess, "run", return_value=completed
        ) as verify:
            output = StringIO()
            with redirect_stdout(output):
                result = cli.run_setup()
        self.assertEqual(result, 0)
        setup.assert_called_once()
        verify.assert_called_once()
        self.assertEqual(verify.call_args.args[0][-1], "--check-session-ready")
        self.assertEqual(output.getvalue(), "\nWow! QuantVex is ready!\n")

    def test_setup_reports_orchestrator_failure(self) -> None:
        with patch(
            "core.control_center.setup.orchestrator.SetupOrchestrator.run",
            side_effect=RuntimeError("runtime preparation failed"),
        ), patch.object(cli, "write_setup_error"):
            output = StringIO()
            with redirect_stdout(output):
                result = cli.run_setup()
        self.assertEqual(result, 2)
        self.assertIn("Setup could not verify the prepared environment.", output.getvalue())
        self.assertNotIn("quantvex doctor", output.getvalue())


class ReadinessValidationTests(unittest.TestCase):
    def test_inspect_includes_the_authoritative_readiness_gate(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            locations = {
                "python": root / "missing-python",
                "uv": root / "missing-uv",
                "lock": root / "missing-lock",
            }
            with patch.object(cli, "check_session_environment") as session_check, patch.object(
                cli, "load_manifest", side_effect=OSError("manifest missing")
            ), patch.object(cli, "paths", return_value=locations), patch.object(
                cli, "STATE_FILE", root / "missing-state.json"
            ):
                checks, _ = cli.inspect()
        session_check.assert_not_called()
        shared_check = next(item for item in checks if item[0] == "Environment and pinned package readiness")
        self.assertFalse(shared_check[1])
        self.assertEqual(shared_check[2], "manifest missing")

    def test_locked_package_versions_accept_post_release_suffix(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            lock = Path(temporary) / "requirements.lock"
            lock.write_text("samplepkg==1.0.post1\n", encoding="utf-8")
            with patch.object(validators.metadata, "version", return_value="1.0.post1"):
                ready, reason = cli.check_locked_packages(lock)
        self.assertTrue(ready, reason)

    def test_locked_package_validator_accepts_extras_and_exact_pin(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            lock = Path(temporary) / "requirements.lock"
            lock.write_text("samplepkg[extra]==1.0\n", encoding="utf-8")
            with patch.object(validators.metadata, "version", return_value="1.0") as version:
                ready, reason = cli.check_locked_packages(lock)
        self.assertTrue(ready, reason)
        version.assert_called_once_with("samplepkg")

    def test_locked_package_validator_rejects_unparseable_pin(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            lock = Path(temporary) / "requirements.lock"
            lock.write_text("samplepkg[extra]==", encoding="utf-8")
            ready, reason = cli.check_locked_packages(lock)
        self.assertFalse(ready)
        self.assertIn("Invalid package pin", reason)

    def test_startup_guard_detects_missing_locked_package(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            lock = Path(temporary) / "requirements.lock"
            lock.write_text("pip==26.3\n", encoding="utf-8")
            with patch.object(validators.metadata, "version", side_effect=validators.metadata.PackageNotFoundError):
                ready, reason = cli.check_locked_packages(lock)
        self.assertFalse(ready)
        self.assertIn("pip", reason)


class ReusableValidatorTests(unittest.TestCase):
    def test_project_registration_validator_is_location_aware(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            registration = root / "registration.json"
            registration.write_text(
                '{"schema_version":1,"project_id":"11111111-1111-4111-8111-111111111111",'
                '"project_location":' + json.dumps(str(root)) + '}',
                encoding="utf-8",
            )
            valid, data, reason = validators.validate_project_registration(registration, root)
            self.assertTrue(valid, reason)
            if data is None:
                self.fail("Valid project registration must return its data.")
            self.assertEqual(data["project_id"], "11111111-1111-4111-8111-111111111111")
            other = root / "relocated"
            other.mkdir()
            valid, _, reason = validators.validate_project_registration(registration, other)
            self.assertFalse(valid)
            self.assertIn("different project location", reason)

    def test_system_info_validator_checks_host_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "system_info.json"
            path.write_text(
                '{"schema_version":1,"status":"success","stage":"system_detection",'
                '"data":{"os":"windows","architecture":"x86_64","platform":"windows-x86_64",'
                '"execution_environment":"native"}}',
                encoding="utf-8",
            )
            valid, _, reason = validators.validate_system_info(
                path,
                expected_os="windows",
                expected_architecture="x86_64",
                expected_platform="windows-x86_64",
                expected_execution_environment="native",
            )
            self.assertTrue(valid, reason)
            valid, _, _ = validators.validate_system_info(
                path,
                expected_os="linux",
                expected_architecture="x86_64",
                expected_platform="linux-x86_64",
                expected_execution_environment="native",
            )
            self.assertFalse(valid)

    def test_environment_manifest_validator_rejects_missing_pins(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "manifest.json"
            path.write_text('{"python_version":"3.14.10"}', encoding="utf-8")
            valid, _, reason = validators.validate_environment_manifest(path)
            self.assertFalse(valid)
            self.assertIn("incomplete", reason)


class ProjectIsolationTests(unittest.TestCase):
    def test_uv_and_temporary_paths_are_project_local(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            temporary_root = Path(temporary)
            temporary_env = temporary_root / "essentials" / "runtime"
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




class DoctorReportingTests(unittest.TestCase):
    def test_healthy_doctor_reports_only_the_setup_module(self) -> None:
        with patch.object(cli, "load_project_registration", return_value={"project_id": "test"}), patch.object(
            cli, "validate_system_info", return_value=(True, {}, "")
        ), patch.object(cli, "inspect", return_value=([( "Internal validator A", True, ""), ("Internal validator B", True, "")], None)):
            output = StringIO()
            with redirect_stdout(output):
                result = cli.show_doctor()
        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue(), "✓ Setup\n\nAll good! No issues found.\n")
        self.assertNotIn("✓ All good!", output.getvalue())
        self.assertNotIn("Internal validator", output.getvalue())

    def test_doctor_aggregates_failures_without_successful_validator_noise(self) -> None:
        failed_checks = [
            ("Project virtual environment", False, "internal path"),
            ("Python runtime version", False, "Expected 3.14; found 3.13"),
            ("Project-local uv", True, "internal path"),
            ("Environment and pinned package readiness", False, "low-level readiness detail"),
        ]
        with patch.object(cli, "load_project_registration", return_value={"project_id": "test"}), patch.object(
            cli, "validate_system_info", return_value=(True, {}, "")
        ), patch.object(cli, "inspect", return_value=(failed_checks, None)):
            output = StringIO()
            with redirect_stdout(output):
                result = cli.show_doctor()
        self.assertEqual(result, 2)
        self.assertIn("✗ Setup", output.getvalue())
        self.assertEqual(output.getvalue().count("project Python environment"), 1)
        self.assertNotIn("Project-local uv", output.getvalue())
        self.assertNotIn("internal path", output.getvalue())
        self.assertNotIn("low-level readiness detail", output.getvalue())
        self.assertIn("quantvex setup", output.getvalue())

    def test_doctor_reports_environment_readiness_failure_when_no_detail_exists(self) -> None:
        with patch.object(cli, "load_project_registration", return_value={"project_id": "test"}), patch.object(
            cli, "validate_system_info", return_value=(True, {}, "")
        ), patch.object(cli, "inspect", return_value=([("Environment and pinned package readiness", False, "")], None)):
            output = StringIO()
            with redirect_stdout(output):
                result = cli.show_doctor()
        self.assertEqual(result, 2)
        self.assertIn("The prepared environment does not match the required configuration.", output.getvalue())

if __name__ == "__main__":
    unittest.main()
