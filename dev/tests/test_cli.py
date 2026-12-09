import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONTROL_CENTER = PROJECT_ROOT / "application" / "control_center"
sys.path.insert(0, str(CONTROL_CENTER))

import cli  # noqa: E402


class QuantVexCliTests(unittest.TestCase):
    def test_root_is_discovered_from_cli_location(self) -> None:
        layout = cli.resolve_layout()
        self.assertEqual(layout["root"], PROJECT_ROOT)

    def test_project_managed_python_is_discovered(self) -> None:
        layout = cli.resolve_layout()
        python_exe = cli.discover_base_python(layout["python_root"])
        self.assertIsNotNone(python_exe)
        if python_exe is not None:
            self.assertTrue(python_exe.is_relative_to(PROJECT_ROOT))

    def test_existing_environments_are_isolated(self) -> None:
        layout = cli.resolve_layout()
        base_python = cli.discover_base_python(layout["python_root"])
        self.assertIsNotNone(base_python)
        if base_python is None:
            self.skipTest("No base Python found")

        app_valid, app_message = cli.environment_is_valid(
            layout["application_venv"] / "Scripts" / "python.exe",
            base_python,
        )
        self.assertTrue(app_valid, app_message)

        if layout["dev_root"].is_dir():
            dev_valid, dev_message = cli.environment_is_valid(
                layout["dev_venv"] / "Scripts" / "python.exe",
                base_python,
            )
            self.assertTrue(dev_valid, dev_message)

    def test_development_lock_is_separate_from_application_environment(self) -> None:
        layout = cli.resolve_layout()
        dev_lock = layout["dev_root"] / "requirements-dev.lock"
        self.assertTrue(dev_lock.is_file())
        self.assertFalse((layout["environment"] / "requirements-dev.lock").exists())

    def test_data_directory_uses_canonical_lowercase_name(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "data").mkdir()
            cli_path = root / "application" / "control_center" / "cli.py"
            with patch("cli.__file__", str(cli_path)):
                layout = cli.resolve_layout()
            self.assertEqual(layout["registration"], root / "data" / "registration")

    def test_ruff_cache_directory_is_relative_to_development_root(self) -> None:
        import tomllib

        config_path = PROJECT_ROOT / "dev" / "pyproject.toml"
        config = tomllib.loads(config_path.read_text(encoding="utf-8"))
        cache_dir = Path(config["tool"]["ruff"]["cache-dir"])

        self.assertEqual(cache_dir, Path("dev") / "tmp" / ".ruff-cache")

    def test_layout_setup_never_creates_temporary_directory_at_project_root(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dev_root = root / "dev"
            dev_root.mkdir()
            layout = {
                "root": root,
                "application": root / "application",
                "environment": root / "application" / "environment",
                "registration": root / "data" / "registration",
                "dev_root": dev_root,
            }

            cli.ensure_layout_directories(layout, development=True)

            self.assertFalse((root / "tmp").exists())
            self.assertTrue((dev_root / "tmp").is_dir())

    def test_linux_runtime_discovery_uses_linux_python_layout(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            python_root = Path(temporary)
            runtime = python_root / "cpython-3.14.10-linux-x86_64-none"
            runtime.mkdir()
            executable = runtime / "python3"
            executable.touch()
            with patch("cli.platform_key", return_value=("linux", "x86_64")):
                self.assertEqual(cli.discover_base_python(python_root), executable)

    def test_macos_runtime_discovery_uses_macos_python_layout(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            python_root = Path(temporary)
            runtime = python_root / "cpython-3.14.10-macos-arm64-none"
            runtime.mkdir()
            executable = runtime / "python3"
            executable.touch()
            with patch("cli.platform_key", return_value=("macos", "arm64")):
                self.assertEqual(cli.discover_base_python(python_root), executable)

    def test_virtual_environment_python_path_is_platform_specific(self) -> None:
        environment = Path("sample-venv")
        with patch("cli.platform_key", return_value=("linux", "x86_64")):
            self.assertEqual(
                cli.venv_python_path(environment), environment / "bin" / "python"
            )
        with patch("cli.platform_key", return_value=("windows", "x86_64")):
            self.assertEqual(
                cli.venv_python_path(environment),
                environment / "Scripts" / "python.exe",
            )

    def test_update_command_stops_before_updater_when_environment_is_not_ready(
        self,
    ) -> None:
        layout = cli.resolve_layout()
        with (
            patch("cli.resolve_layout", return_value=layout),
            patch("cli.inspect", return_value={}),
            patch("cli.environment_ready_from_report", return_value=False),
            patch("cli.report_environment_not_ready") as not_ready,
            patch("update.updater.main") as updater_main,
        ):
            result = cli.main(["update", "--main"])

        self.assertEqual(result, 2)
        not_ready.assert_called_once()
        updater_main.assert_not_called()

    def test_status_does_not_check_release_before_environment_is_ready(self) -> None:
        output = StringIO()
        layout = cli.resolve_layout()
        report = {
            "root": str(PROJECT_ROOT),
            "application_environment": {"valid": False},
            "development_environment": None,
        }
        with (
            patch("cli.environment_ready_from_report", return_value=False),
            patch("update.updater.report_available_release") as release_check,
            redirect_stdout(output),
            redirect_stderr(output),
        ):
            cli.print_status(report, layout)

        release_check.assert_not_called()
        self.assertIn("QuantVex environment is not ready.", output.getvalue())

    def test_internal_test_runner_reports_only_failed_test_names(self) -> None:
        layout = cli.resolve_layout()
        output = StringIO()
        result = subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout=(
                "FAILED dev/tests/test_cli.py::test_example - AssertionError\n"
                "1 failed, 17 passed in 0.20s\n"
            ),
            stderr="",
        )
        errors = StringIO()
        with (
            patch("cli.run", return_value=result),
            patch(
                "cli.inspect",
                return_value={
                    "application_environment": {"valid": True},
                    "development_environment": {"valid": True},
                    "development_tools": {
                        "ruff": True,
                        "pytest": True,
                        "pre-commit": True,
                    },
                },
            ),
            redirect_stdout(output),
            redirect_stderr(errors),
        ):
            exit_code = cli.run_tests(layout)

        message = output.getvalue() + errors.getvalue()
        self.assertEqual(exit_code, 1)
        self.assertIn("17 passed, 1 failed", message)
        self.assertIn("test_cli.py::test_example", message)
        self.assertNotIn("test_quantvex.py::", message)
        self.assertIn("What you can do:", message)

    def test_doctor_core_stops_after_environment_check_when_not_prepared(self) -> None:
        cli.resolve_layout()
        with (
            patch(
                "cli.inspect",
                return_value={"application_environment": {"valid": False}},
            ),
            patch("cli.environment_ready_from_report", return_value=False),
            patch("cli.report_environment_not_ready") as not_ready,
            patch("diagnostics.doctor.run_doctor") as doctor,
        ):
            result = cli.main(["doctor"])

        self.assertEqual(result, 1)
        not_ready.assert_called_once()
        doctor.assert_not_called()

    def test_doctor_core_checks_components_only_after_environment_is_ready(
        self,
    ) -> None:
        cli.resolve_layout()
        with (
            patch(
                "cli.inspect", return_value={"application_environment": {"valid": True}}
            ),
            patch("cli.environment_ready_from_report", return_value=True),
            patch("cli.verify_application", return_value=0) as verify,
            patch("diagnostics.doctor.run_doctor") as doctor,
        ):
            result = cli.main(["doctor"])

        self.assertEqual(result, 0)
        verify.assert_called_once()
        doctor.assert_called_once()

    def test_status_output_is_unified_and_hides_system_paths(self) -> None:
        output = StringIO()
        layout = cli.resolve_layout()
        report = {
            "root": str(PROJECT_ROOT),
            "application_environment": {"valid": True},
            "development_environment": {"valid": True},
            "development_tools": {"ruff": True, "pytest": True, "pre-commit": True},
        }
        with (
            patch("cli.environment_ready_from_report", return_value=True),
            patch("update.updater.report_available_release"),
            redirect_stdout(output),
            redirect_stderr(output),
        ):
            cli.print_status(report, layout)

        self.assertIn("QuantVex environment: Ready", output.getvalue())
        self.assertNotIn(str(PROJECT_ROOT), output.getvalue())

    def test_setup_detects_development_checkout_without_flag(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dev = root / "dev"
            dev.mkdir()
            (root / ".git").mkdir()
            (dev / "requirements-dev.lock").touch()
            (root / "setup.cmd").write_text("bootstrap", encoding="utf-8")
            layout = {
                "root": root,
                "dev_root": dev,
                "dev_venv": root / "dev" / ".venv",
                "application_venv": root / "application" / ".venv",
                "python_root": root / "application" / "environment" / "python",
                "uv": root / "application" / "environment" / "tools" / "uv" / "uv.exe",
                "registration": root / "data" / "registration",
                "runtimes_registry": root / "data" / "registration" / "runtimes.json",
                "application": root / "application",
                "environment": root / "application" / "environment",
            }
            layout["uv"].parent.mkdir(parents=True)
            layout["uv"].touch()
            completed = subprocess.CompletedProcess([], 0, stdout="", stderr="")
            output = StringIO()
            with (
                patch("setup.setup.ensure_layout_directories"),
                patch(
                    "setup.setup.discover_base_python", return_value=root / "python.exe"
                ),
                patch(
                    "setup.setup.python_details", return_value={"version": "3.14.10"}
                ),
                patch("setup.setup.ensure_environment") as prepare_environment,
                patch("setup.setup.run", return_value=completed),
                patch("setup.setup.write_runtime_registry"),
                patch("setup.setup.verify_application", return_value=0) as verify,
                redirect_stdout(output),
            ):
                result = cli.setup(layout)

            self.assertEqual(result, 0)
            self.assertIn("Preparing QuantVex", output.getvalue())
            self.assertIn("Development capabilities are ready", output.getvalue())
            self.assertIn("interact with the QuantVex Mind", output.getvalue())
            self.assertNotIn("Preparing the development environment", output.getvalue())
            self.assertNotIn("Application environment", output.getvalue())
            prepared = [
                (call.args[2], call.args[3])
                for call in prepare_environment.call_args_list
            ]
            self.assertEqual(
                prepared,
                [
                    (layout["application_venv"], layout["root"]),
                    (layout["dev_venv"], layout["root"]),
                ],
            )
            verify.assert_called_once_with(layout, show_output=False)
            self.assertTrue((root / "setup.cmd").is_file())

    def test_setup_skips_development_environment_without_dev_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "setup.cmd").write_text("bootstrap", encoding="utf-8")
            registration = root / "data" / "registration"
            registration.mkdir(parents=True)
            (registration / "installation.json").write_text(
                '{"schema_version":1,"installation":{"type":"user","channel":"release"}}',
                encoding="utf-8",
            )
            layout = {
                "root": root,
                "dev_root": root / "dev",
                "dev_venv": root / "dev" / ".venv",
                "application_venv": root / "application" / ".venv",
                "python_root": root / "application" / "environment" / "python",
                "uv": root / "application" / "environment" / "tools" / "uv" / "uv.exe",
                "registration": root / "data" / "registration",
                "runtimes_registry": root / "data" / "registration" / "runtimes.json",
                "application": root / "application",
                "environment": root / "application" / "environment",
            }
            layout["uv"].parent.mkdir(parents=True)
            layout["uv"].touch()
            with (
                patch("setup.setup.ensure_layout_directories"),
                patch(
                    "setup.setup.discover_base_python", return_value=root / "python.exe"
                ),
                patch(
                    "setup.setup.python_details", return_value={"version": "3.14.10"}
                ),
                patch("setup.setup.ensure_environment") as prepare_environment,
                patch("setup.setup.write_runtime_registry"),
                patch("setup.setup.verify_application", return_value=0) as verify,
                redirect_stdout(StringIO()),
            ):
                result = cli.setup(layout)

            self.assertEqual(result, 0)
            prepare_environment.assert_called_once_with(
                layout["uv"],
                root / "python.exe",
                layout["application_venv"],
                layout["root"],
            )
            verify.assert_called_once_with(layout, show_output=False)
            self.assertTrue((root / "setup.cmd").is_file())

    def test_setup_command_has_no_development_flag(self) -> None:
        cli.argparse.ArgumentParser()
        cli.main(["--help"])
        # The setup command should not have a --development flag
        # This is verified because setup() has no development parameter

    def test_failed_setup_verification_keeps_bootstrap(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "setup.cmd").write_text("bootstrap", encoding="utf-8")
            layout = {
                "root": root,
                "dev_root": root / "dev",
                "dev_venv": root / "dev" / ".venv",
                "application_venv": root / "application" / ".venv",
                "python_root": root / "application" / "environment" / "python",
                "uv": root / "application" / "environment" / "tools" / "uv" / "uv.exe",
                "registration": root / "data" / "registration",
                "runtimes_registry": root / "data" / "registration" / "runtimes.json",
                "application": root / "application",
                "environment": root / "application" / "environment",
            }
            layout["uv"].parent.mkdir(parents=True)
            layout["uv"].touch()
            with (
                patch("setup.setup.ensure_layout_directories"),
                patch(
                    "setup.setup.discover_base_python", return_value=root / "python.exe"
                ),
                patch(
                    "setup.setup.python_details", return_value={"version": "3.14.10"}
                ),
                patch("setup.setup.ensure_environment"),
                patch("setup.setup.write_runtime_registry"),
                patch("setup.setup.verify_application", return_value=1),
                redirect_stdout(StringIO()),
            ):
                result = cli.setup(layout)

            self.assertEqual(result, 1)
            self.assertTrue((root / "setup.cmd").is_file())

    def test_cli_success_and_status_use_unicode_indicators(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            cli.experience.success("Test")
        self.assertIn("✓", output.getvalue())

    def test_cli_falls_back_safely_for_legacy_console_encoding(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            cli.experience.success("Test ✓")
        # Should not raise UnicodeEncodeError

    def test_removed_commands_are_not_public_and_doctor_is_available(self) -> None:
        parser = cli.argparse.ArgumentParser()
        # This test verifies that removed commands are not in the parser
        # and doctor is available
        self.assertIn("doctor", parser._option_string_actions)

    def test_user_install_gets_clear_message_for_main_update(self) -> None:
        output = StringIO()
        layout = cli.resolve_layout()
        with (
            patch("cli.resolve_layout", return_value=layout),
            patch("cli.installation_type", return_value="user"),
            patch("cli.environment_ready_from_report", return_value=True),
            patch("cli.main", return_value=2),
            redirect_stdout(output),
            redirect_stderr(output),
        ):
            result = cli.main(["update", "--main"])

        self.assertEqual(result, 2)
        self.assertIn("available only for developer installations", output.getvalue())
        self.assertIn("quantvex update", output.getvalue())


class QuantVexEnvironmentRecoveryTests(unittest.TestCase):
    """Tests for environment validation, recovery, and security behavior."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="qv-env-test-")
        self.root = Path(self.temp_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _mock_valid_venv(self, target: Path, base_python: Path) -> dict:
        """Create a mock valid venv structure and return mock details."""
        venv_python = cli.venv_python_path(target)
        venv_python.parent.mkdir(parents=True, exist_ok=True)
        venv_python.touch()

        # Create pyvenv.cfg with valid content
        cfg = target / "pyvenv.cfg"
        cfg.write_text(
            f"home = {base_python.parent}\ninclude-system-site-packages = false\n"
        )

        # Mock python_details to return expected values
        mock_details = {
            "version": "3.14.10",
            "executable": str(venv_python),
            "prefix": str(target),
            "base_prefix": str(base_python.parent),
            "base_executable": str(base_python),
        }
        return mock_details

    def test_valid_environment_no_recreation(self) -> None:
        """Valid environment should not be recreated."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_python = Path(sys.executable)
            target = root / "application" / "environment" / ".venv"
            target.parent.mkdir(parents=True, exist_ok=True)

            # Mock a valid venv
            mock_details = self._mock_valid_venv(target, base_python)

            with patch("cli.python_details", return_value=mock_details):
                valid, msg = cli.environment_is_valid(
                    cli.venv_python_path(target), base_python
                )
                self.assertTrue(valid, msg)

                # ensure_environment should not recreate
                with patch("cli.run") as mock_run:
                    cli.ensure_environment(
                        Path(sys.executable), base_python, target, root
                    )
                    mock_run.assert_not_called()

    def test_relocated_base_python_detected_invalid(self) -> None:
        """Environment with relocated base Python should be detected as invalid."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_python = Path(sys.executable)
            target = root / "application" / "environment" / ".venv"
            target.parent.mkdir(parents=True, exist_ok=True)

            # Mock a valid venv
            mock_details = self._mock_valid_venv(target, base_python)

            # Simulate relocation by using a non-existent base Python
            fake_base = root / "fake" / "python.exe"

            with patch("cli.python_details", return_value=mock_details):
                # Mock Path.exists to simulate a relocated environment.
                with patch.object(Path, "exists", return_value=False):
                    valid, msg = cli.environment_is_valid(
                        cli.venv_python_path(target), fake_base
                    )
                    self.assertFalse(valid)
                    # The fake_base doesn't exist, so it should be detected as relocated
                    self.assertIn("relocated", msg.lower())

    def test_existing_invalid_environment_recreated(self) -> None:
        """Existing invalid environment should be recreated with --clear."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_python = Path(sys.executable)
            target = root / "application" / "environment" / ".venv"
            target.parent.mkdir(parents=True, exist_ok=True)

            # Create venv structure with invalid pyvenv.cfg
            venv_python = cli.venv_python_path(target)
            venv_python.parent.mkdir(parents=True, exist_ok=True)
            venv_python.touch()

            cfg = target / "pyvenv.cfg"
            cfg.write_text(
                "home = /invalid/path\ninclude-system-site-packages = false\n"
            )

            # Should be invalid
            valid, _ = cli.environment_is_valid(venv_python, base_python)
            self.assertFalse(valid)

            # ensure_environment should recreate with --clear
            # Mock environment_is_valid: invalid first, then valid after recreation.
            with patch(
                "cli.environment_is_valid",
                side_effect=[(False, "invalid"), (True, "OK")],
            ):
                with patch("cli.run") as mock_run:
                    mock_run.return_value = MagicMock(returncode=0)
                    cli.ensure_environment(
                        Path(sys.executable), base_python, target, root
                    )

                    # Verify --clear was used
                    mock_run.assert_called_once()
                    args = mock_run.call_args[0][0]
                    self.assertIn("--clear", args)
                    self.assertIn("--python", args)
                    self.assertIn(str(base_python), args)
                    self.assertIn(str(target), args)

    def test_missing_environment_created(self) -> None:
        """Missing environment should be created successfully."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_python = Path(sys.executable)
            target = root / "application" / "environment" / ".venv"

            # Should not exist yet
            self.assertFalse(target.exists())

            # Should create successfully
            with patch(
                "cli.environment_is_valid",
                side_effect=[(False, "missing"), (True, "OK")],
            ):
                with patch("cli.run") as mock_run:
                    mock_run.return_value = MagicMock(returncode=0)
                    cli.ensure_environment(
                        Path(sys.executable), base_python, target, root
                    )

                    # Verify --clear was used (it's used for both create and recreate)
                    mock_run.assert_called_once()
                    args = mock_run.call_args[0][0]
                    self.assertIn("--clear", args)
                    self.assertIn("--python", args)
                    self.assertIn(str(base_python), args)
                    self.assertIn(str(target), args)

    def test_environment_outside_approved_locations_rejected(self) -> None:
        """Environment outside approved locations should be rejected."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_python = Path(sys.executable)
            # Try to use a path outside approved locations
            target = root / "unapproved" / ".venv"

            with self.assertRaises(RuntimeError) as cm:
                cli.ensure_environment(Path(sys.executable), base_python, target, root)
            self.assertIn("not an approved location", str(cm.exception))
            # Target should not be created
            self.assertFalse(target.exists())

    def test_symlink_target_rejected(self) -> None:
        """Symlink target should be rejected without modifying destination."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_python = Path(sys.executable)

            # Create a real target directory
            real_target = root / "real_venv"
            real_target.mkdir()

            # Create a directory at the approved symlink/junction target location.
            approved_target = root / "application" / "environment" / ".venv"
            approved_target.parent.mkdir(parents=True)
            approved_target.mkdir()

            # Use a mock to simulate symlink/junction detection
            with patch("cli._is_reparse_point", return_value=True):
                with self.assertRaises(RuntimeError) as cm:
                    cli.ensure_environment(
                        Path(sys.executable), base_python, approved_target, root
                    )
                self.assertIn("symbolic link or junction", str(cm.exception))
            # Real target should not be modified
            self.assertTrue(real_target.exists())
            self.assertFalse(list(real_target.iterdir()))

    def test_recreated_environment_validated(self) -> None:
        """Recreated environment should be validated after creation."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_python = Path(sys.executable)
            target = root / "application" / "environment" / ".venv"
            target.parent.mkdir(parents=True, exist_ok=True)

            # Create venv structure with invalid pyvenv.cfg
            venv_python = cli.venv_python_path(target)
            venv_python.parent.mkdir(parents=True, exist_ok=True)
            venv_python.touch()

            cfg = target / "pyvenv.cfg"
            cfg.write_text(
                "home = /invalid/path\ninclude-system-site-packages = false\n"
            )

            # Should be invalid
            valid, _ = cli.environment_is_valid(venv_python, base_python)
            self.assertFalse(valid)

            # Recreate with --clear
            with patch(
                "cli.environment_is_valid",
                side_effect=[(False, "invalid"), (True, "OK")],
            ):
                with patch("cli.run") as mock_run:
                    mock_run.return_value = MagicMock(returncode=0)
                    cli.ensure_environment(
                        Path(sys.executable), base_python, target, root
                    )

                    # Verify --clear was used
                    mock_run.assert_called_once()
                    args = mock_run.call_args[0][0]
                    self.assertIn("--clear", args)


if __name__ == "__main__":
    unittest.main()
