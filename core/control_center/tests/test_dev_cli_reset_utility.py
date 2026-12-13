"""Developer-only reset dispatch remains optional in public checkouts."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class DeveloperResetUtilityTests(unittest.TestCase):
    def test_dev_workspace_is_local_only_and_gitignored(self) -> None:
        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("/dev/", gitignore)

    def test_native_launchers_guard_optional_reset_scripts(self) -> None:
        windows = (ROOT / "core/launcher/windows/quantvex.ps1").read_text(encoding="utf-8-sig")
        posix = (ROOT / "core/launcher/posix/quantvex").read_text(encoding="utf-8-sig")

        self.assertIn("Test-Path -LiteralPath (Join-Path $root 'dev') -PathType Container", windows)
        self.assertIn("$commandName -eq 'reset_setup'", windows)
        self.assertIn("Join-Path $root 'dev\\cli\\reset_setup.ps1'", windows)
        self.assertIn("Test-Path -LiteralPath $resetScript -PathType Leaf", windows)

        self.assertIn('[ -d "$ROOT/dev" ] && [ "$COMMAND" = reset_setup ]', posix)
        self.assertIn('[ -f "$ROOT/dev/cli/reset_setup.sh" ]', posix)
        self.assertIn('$ROOT/dev/cli/reset_setup.sh', posix)

        self.assertNotIn("This developer-only command is unavailable", windows)
        self.assertNotIn("This developer-only command is unavailable", posix)
        self.assertLess(windows.index("$commandName -eq 'reset_setup'"), windows.index("$identityValid"))
        self.assertLess(posix.index('[ "$COMMAND" = reset_setup ]'), posix.index("PROFILE_VALID=0"))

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
