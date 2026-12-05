import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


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

    def test_posix_launcher_uses_only_project_relative_runtime(self) -> None:
        launcher = (PROJECT_ROOT / "setup").read_text(encoding="utf-8")
        self.assertIn('PROJECT_ROOT="$(CDPATH= cd --', launcher)
        self.assertIn('"$PYTHON" "$CLI" setup', launcher)
        self.assertNotIn("sudo ", launcher)


if __name__ == "__main__":
    unittest.main()
