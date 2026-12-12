"""Developer-only reset command is routed through the native project CLI."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class DeveloperResetUtilityTests(unittest.TestCase):
    def test_reset_scripts_live_only_under_dev_cli(self) -> None:
        self.assertTrue((ROOT / "dev/cli/reset_setup.ps1").is_file())
        self.assertTrue((ROOT / "dev/cli/reset_setup.sh").is_file())
        self.assertFalse((ROOT / "core/control_center/system/setup/reset_setup.ps1").exists())
        self.assertFalse((ROOT / "core/control_center/system/setup/reset_setup.sh").exists())

    def test_reset_scripts_resolve_project_root_from_dev_cli(self) -> None:
        powershell = (ROOT / "dev/cli/reset_setup.ps1").read_text(encoding="utf-8-sig")
        posix = (ROOT / "dev/cli/reset_setup.sh").read_text(encoding="utf-8-sig")
        self.assertIn("Join-Path $PSScriptRoot '..\\..'", powershell)
        self.assertIn('$SCRIPT_DIR/../..', posix)
        self.assertIn("bootstrap_manifest.json", powershell)
        self.assertIn("bootstrap_manifest.json", posix)

    def test_native_launchers_route_hidden_command_only_when_dev_utility_exists(self) -> None:
        windows = (ROOT / "core/launcher/windows/quantvex.ps1").read_text(encoding="utf-8-sig")
        posix = (ROOT / "core/launcher/posix/quantvex").read_text(encoding="utf-8-sig")
        self.assertIn("$commandName -eq 'reset_setup'", windows)
        self.assertIn("Join-Path $root 'dev\\cli'", windows)
        self.assertIn("Join-Path $devCli 'reset_setup.ps1'", windows)
        self.assertIn("Test-Path -LiteralPath $devCli -PathType Container", windows)
        self.assertIn('if [ "$COMMAND" = reset_setup ] && [ -d "$ROOT/dev/cli" ]', posix)
        self.assertIn('$ROOT/dev/cli/reset_setup.sh', posix)
        self.assertNotIn("This developer-only command is unavailable", windows)
        self.assertNotIn("This developer-only command is unavailable", posix)
        self.assertLess(windows.index("$commandName -eq 'reset_setup'"), windows.index("$validCommands"))
        self.assertLess(posix.index('if [ "$COMMAND" = reset_setup ]'), posix.index('case "$COMMAND" in'))

    def test_reset_command_is_hidden_from_public_help(self) -> None:
        windows = (ROOT / "core/launcher/windows/quantvex.ps1").read_text(encoding="utf-8-sig")
        posix = (ROOT / "core/launcher/posix/quantvex").read_text(encoding="utf-8-sig")
        python_cli = (ROOT / "core/control_center/core/cli/main.py").read_text(encoding="utf-8-sig")
        self.assertNotIn("reset_setup", windows[windows.index("if ($commandName -in @("):])
        self.assertNotIn("reset_setup", posix[posix.index('if [ "$COMMAND" = help ]'):])
        self.assertNotIn("reset_setup", python_cli[python_cli.index('if args.command == "help"'):])

    def test_pre_setup_doctor_uses_split_runtime_validators(self) -> None:
        windows = (ROOT / "core/launcher/windows/quantvex.ps1").read_text(encoding="utf-8-sig")
        posix = (ROOT / "core/launcher/posix/quantvex").read_text(encoding="utf-8-sig")
        for relative in (
            "validation\\tools\\executable_version.psm1",
            "validation\\python\\python_runtime.psm1",
            "validation\\python\\virtual_environment.psm1",
            "validation\\environment\\environment_state.psm1",
            "validation\\environment\\dependency_sync.psm1",
        ):
            self.assertIn(relative, windows)
        for relative in (
            "validation/tools/executable_version.sh",
            "validation/python/python_runtime.sh",
            "validation/python/virtual_environment.sh",
            "validation/environment/environment_state.sh",
            "validation/environment/dependency_sync.sh",
        ):
            self.assertIn(relative, posix)


if __name__ == "__main__":
    unittest.main()
