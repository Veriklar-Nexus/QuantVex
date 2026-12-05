import importlib.util
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP_PATH = PROJECT_ROOT / "setup.py"

bootstrap = None
if BOOTSTRAP_PATH.is_file():
    SPEC = importlib.util.spec_from_file_location(
        "quantvex_setup_bootstrap", BOOTSTRAP_PATH
    )
    assert SPEC is not None and SPEC.loader is not None
    bootstrap = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(bootstrap)


@unittest.skipUnless(
    BOOTSTRAP_PATH.is_file(),
    "Temporary setup.py is removed after a successful first installation.",
)
class QuantVexSetupBootstrapTests(unittest.TestCase):
    def test_project_root_is_resolved_from_setup_file(self) -> None:
        self.assertEqual(bootstrap.resolve_project_root(), PROJECT_ROOT)

    def test_bundled_windows_python_is_discovered(self) -> None:
        python_exe = bootstrap.discover_bundled_python(
            PROJECT_ROOT, "windows", "x86_64"
        )
        self.assertIsNotNone(python_exe)
        self.assertEqual(
            python_exe,
            PROJECT_ROOT
            / "application"
            / "environment"
            / "python"
            / "cpython-3.14.10-windows-x86_64-none"
            / "python.exe",
        )

    def test_setup_command_uses_bundled_python_not_caller_python(self) -> None:
        command = bootstrap.build_setup_command(PROJECT_ROOT, "windows", "x86_64")
        self.assertEqual(
            Path(command[0]),
            bootstrap.discover_bundled_python(PROJECT_ROOT, "windows", "x86_64"),
        )
        self.assertEqual(
            command[1],
            str(PROJECT_ROOT / "application" / "control_center" / "cli.py"),
        )
        self.assertEqual(command[2], "setup")

    def test_missing_platform_runtime_is_reported(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "No bundled Python runtime"):
            bootstrap.build_setup_command(PROJECT_ROOT, "linux", "x86_64")


if __name__ == "__main__":
    unittest.main()
