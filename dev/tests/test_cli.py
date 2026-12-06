import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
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

        self.assertEqual(cache_dir, Path("tmp") / ".ruff-cache")
        self.assertFalse((PROJECT_ROOT / "dev" / "dev").exists())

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

    def test_test_command_reports_only_failed_test_names(self) -> None:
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

    def test_status_output_is_user_friendly_and_hides_system_paths(self) -> None:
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
        with redirect_stdout(output):
            cli.print_status(report)

        message = output.getvalue()
        self.assertIn("QuantVex status", message)
        self.assertIn("Application: Ready", message)
        self.assertIn("Development environment: Setup required", message)
        self.assertIn("Development tool (ruff): Available", message)
        self.assertIn("Development tool (pre-commit): Missing", message)
        self.assertNotIn(str(PROJECT_ROOT), message)
        self.assertNotIn("\\app", message)


if __name__ == "__main__":
    unittest.main()
