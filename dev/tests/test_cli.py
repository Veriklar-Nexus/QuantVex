import sys
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
