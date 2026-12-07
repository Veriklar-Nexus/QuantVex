import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO, TextIOWrapper
from pathlib import Path
from unittest.mock import patch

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
        self.assertTrue(python_exe.is_relative_to(PROJECT_ROOT))

    def test_existing_environments_are_isolated(self) -> None:
        layout = cli.resolve_layout()
        base_python = cli.discover_base_python(layout["python_root"])
        self.assertIsNotNone(base_python)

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
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            layout = {
                "root": root,
                "python_root": root / "python",
                "application_venv": root / "application" / ".venv",
                "dev_root": root / "dev",
                "dev_venv": root / "dev" / ".venv",
                "uv": root / "uv.exe",
                "control_center": root / "application" / "control_center",
            }
            output = StringIO()
            with (
                patch("cli.discover_base_python", return_value=root / "python.exe"),
                patch("cli.environment_is_valid", return_value=(False, "not created")),
                patch("cli.installation_type", return_value="user"),
                patch(
                    "cli.Path.is_file",
                    side_effect=AssertionError("component checks must be skipped"),
                ),
                redirect_stdout(output),
                redirect_stderr(output),
            ):
                result = cli.verify_application(layout)

            self.assertEqual(result, 1)
            message = output.getvalue()
            self.assertEqual(
                message.strip(),
                "! QuantVex environment is not ready.\n"
                "  What you can do: Please run 'quantvex setup' to prepare the "
                "required environment, then try again.",
            )
            self.assertNotIn("Bundled Python runtime:", message)
            self.assertNotIn("Application CLI:", message)
            self.assertNotIn("prompt receiver:", message)

    def test_doctor_core_checks_components_only_after_environment_is_ready(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            layout = {
                "root": root,
                "python_root": root / "python",
                "application_venv": root / "application" / ".venv",
                "dev_root": root / "dev",
                "dev_venv": root / "dev" / ".venv",
                "uv": root / "uv.exe",
                "control_center": root / "application" / "control_center",
            }
            layout["control_center"].mkdir(parents=True)
            (layout["control_center"] / "cli.py").touch()
            (root / "quantvex_mind").mkdir()
            (root / "quantvex_mind" / "quantvex.py").touch()
            (root / "quantvex_mind" / "intent_advisor.py").touch()
            layout["uv"].touch()
            output = StringIO()
            with (
                patch("cli.discover_base_python", return_value=root / "python.exe"),
                patch("cli.environment_is_valid", return_value=(True, "ready")),
                redirect_stdout(output),
            ):
                result = cli.verify_application(layout)

            self.assertEqual(result, 0)
            message = output.getvalue()
            self.assertIn("QuantVex environment: Verified", message)
            self.assertIn("Bundled Python runtime: Verified", message)
            self.assertIn("Application CLI: Verified", message)
            self.assertIn("Intent Advisor prompt receiver: Verified", message)

    def test_status_output_is_unified_and_hides_system_paths(self) -> None:
        output = StringIO()
        report = {
            "root": str(PROJECT_ROOT),
            "application_environment": {
                "valid": True,
                "path": str(PROJECT_ROOT / "app"),
            },
            "development_environment": {
                "valid": False,
                "path": str(PROJECT_ROOT / "dev"),
            },
            "development_tools": {"ruff": True, "pytest": True, "pre-commit": False},
        }
        with redirect_stdout(output), redirect_stderr(output):
            cli.print_status(report)

        message = output.getvalue()
        self.assertEqual(
            message.strip(),
            "! QuantVex environment is not ready.\n"
            "  What you can do: Please run 'quantvex setup' to prepare the "
            "required environment, then try again.",
        )
        self.assertNotIn("QuantVex status", message)
        self.assertNotIn("Application:", message)
        self.assertNotIn("Development tool", message)
        self.assertNotIn(str(PROJECT_ROOT), message)
        self.assertNotIn("\\app", message)

    def test_setup_detects_development_checkout_without_flag(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dev = root / "dev"
            dev.mkdir()
            (root / ".git").mkdir()
            (root / ".git" / "quantvex-development").write_text("dev", encoding="utf-8")
            (dev / "requirements-dev.lock").touch()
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
            prepared = [call.args[2] for call in prepare_environment.call_args_list]
            self.assertEqual(prepared, [layout["application_venv"], layout["dev_venv"]])
            verify.assert_called_once_with(layout, show_output=False)

    def test_setup_skips_development_environment_without_dev_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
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
                layout["uv"], root / "python.exe", layout["application_venv"]
            )
            verify.assert_called_once_with(layout, show_output=False)

    def test_setup_command_has_no_development_flag(self) -> None:
        with self.assertRaises(SystemExit):
            cli.main(["setup", "--development"])

    def test_zip_install_cleanup_removes_only_known_setup_launchers(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            layout = {"root": root}
            launchers = ("setup", "setup.cmd", "setup.ps1")
            for name in launchers:
                (root / name).write_text("bootstrap", encoding="utf-8")
            (root / "README.md").write_text("user/project file", encoding="utf-8")
            (root / "data").mkdir()
            (root / "data" / "user.txt").write_text("preserve", encoding="utf-8")

            cli.cleanup_first_run_launchers(layout)

            self.assertFalse(any((root / name).exists() for name in launchers))
            self.assertTrue((root / "README.md").is_file())
            self.assertEqual((root / "data" / "user.txt").read_text(), "preserve")

    def test_developer_directory_keeps_setup_launchers_without_git_marker(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dev_root = root / "dev"
            dev_root.mkdir()
            layout = {"root": root, "dev_root": dev_root}
            for name in ("setup", "setup.cmd", "setup.ps1"):
                (root / name).write_text("bootstrap", encoding="utf-8")

            cli.cleanup_first_run_launchers(layout)

            self.assertTrue(
                all(
                    (root / name).is_file()
                    for name in ("setup", "setup.cmd", "setup.ps1")
                )
            )

    def test_git_metadata_without_marker_does_not_preserve_launchers(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / ".git").mkdir()
            layout = {"root": root}
            for name in ("setup", "setup.cmd", "setup.ps1"):
                (root / name).write_text("bootstrap", encoding="utf-8")

            cli.cleanup_first_run_launchers(layout)

            self.assertFalse(
                any(
                    (root / name).exists()
                    for name in ("setup", "setup.cmd", "setup.ps1")
                )
            )

    def test_failed_setup_verification_keeps_bootstrap_launchers(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dev = root / "dev"
            dev.mkdir()
            (root / ".git").mkdir()
            (root / ".git" / "quantvex-development").write_text("dev", encoding="utf-8")
            (dev / "requirements-dev.lock").touch()
            layout = {
                "root": root,
                "dev_root": dev,
                "dev_venv": dev / ".venv",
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
            for name in ("setup", "setup.cmd", "setup.ps1"):
                (root / name).write_text("bootstrap", encoding="utf-8")
            completed = subprocess.CompletedProcess([], 0, stdout="", stderr="")
            with (
                patch("setup.setup.ensure_layout_directories"),
                patch(
                    "setup.setup.discover_base_python", return_value=root / "python.exe"
                ),
                patch(
                    "setup.setup.python_details", return_value={"version": "3.14.10"}
                ),
                patch("setup.setup.ensure_environment"),
                patch("setup.setup.run", return_value=completed),
                patch("setup.setup.write_runtime_registry"),
                patch("setup.setup.verify_application", return_value=1),
                redirect_stdout(StringIO()),
                self.assertRaises(RuntimeError),
            ):
                cli.setup(layout)

            self.assertTrue(
                all(
                    (root / name).is_file()
                    for name in ("setup", "setup.cmd", "setup.ps1")
                )
            )

    def test_cli_success_and_status_use_unicode_indicators(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            cli.experience.success("Ready.")
            cli.experience.status("QuantVex", "Ready", good=True)
        self.assertIn("✓ Ready.", output.getvalue())
        self.assertIn("✓ QuantVex: Ready", output.getvalue())

    def test_cli_falls_back_safely_for_legacy_console_encoding(self) -> None:
        buffer = BytesIO()
        legacy_stream = TextIOWrapper(buffer, encoding="cp1252")
        cli.experience.message("✓ Ready.", stream=legacy_stream)
        legacy_stream.flush()
        self.assertEqual(buffer.getvalue().decode("cp1252").strip(), "[OK] Ready.")

    def test_removed_commands_are_not_public_and_doctor_is_available(self) -> None:
        output = StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as raised:
            cli.main(["--help"])
        self.assertEqual(raised.exception.code, 0)
        help_text = output.getvalue()
        self.assertIn("doctor", help_text)
        self.assertNotIn("verify", help_text)
        self.assertNotIn("test", help_text)

    def test_user_install_gets_clear_message_for_main_update(self) -> None:
        layout = cli.resolve_layout()
        output = StringIO()
        with (
            patch("cli.resolve_layout", return_value=layout),
            patch("cli.installation_type", return_value="user"),
            redirect_stdout(output),
            redirect_stderr(output),
        ):
            result = cli.main(["update", "--main"])
        self.assertEqual(result, 2)
        self.assertIn("available only for developer installations", output.getvalue())
        self.assertIn("quantvex update", output.getvalue())


if __name__ == "__main__":
    unittest.main()
