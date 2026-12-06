import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONTROL_CENTER = PROJECT_ROOT / "application" / "control_center"
sys.path.insert(0, str(CONTROL_CENTER))

import cli  # noqa: E402


class QuantVexSetupLauncherTests(unittest.TestCase):
    def test_all_platform_launchers_are_in_project_root(self) -> None:
        for launcher in ("setup.cmd", "setup.ps1", "setup"):
            with self.subTest(launcher=launcher):
                self.assertTrue((PROJECT_ROOT / launcher).is_file())

    def test_windows_launchers_delegate_to_project_cli(self) -> None:
        command_launcher = (PROJECT_ROOT / "setup.cmd").read_text(encoding="utf-8")
        powershell_launcher = (PROJECT_ROOT / "setup.ps1").read_text(encoding="utf-8")
        self.assertIn("application\\control_center\\quantvex.cmd", command_launcher)
        self.assertIn("& $Launcher setup", powershell_launcher)
        self.assertIn(".git\\quantvex-development", command_launcher)
        self.assertIn(".git\\quantvex-development", powershell_launcher)

    def test_cli_cleanup_uses_explicit_local_development_marker(self) -> None:
        import inspect

        source = inspect.getsource(cli.cleanup_first_run_launchers)
        self.assertIn("quantvex-development", source)
        self.assertIn("git_metadata.is_dir()", source)

    def test_python_bytecode_is_disabled_by_project_launchers(self) -> None:
        command_launcher = (
            PROJECT_ROOT / "application" / "control_center" / "quantvex.cmd"
        ).read_text(encoding="utf-8")
        posix_launcher = (PROJECT_ROOT / "setup").read_text(encoding="utf-8")
        self.assertIn("PYTHONDONTWRITEBYTECODE=1", command_launcher)
        self.assertIn("PYTHONDONTWRITEBYTECODE=1", posix_launcher)

    def test_posix_launcher_uses_only_project_relative_runtime(self) -> None:
        launcher = (PROJECT_ROOT / "setup").read_text(encoding="utf-8")
        self.assertIn('PROJECT_ROOT="$(CDPATH= cd --', launcher)
        self.assertIn('"$PYTHON" "$CLI" setup', launcher)
        self.assertIn(".git/quantvex-development", launcher)
        self.assertNotIn("sudo ", launcher)


if __name__ == "__main__":
    unittest.main()
