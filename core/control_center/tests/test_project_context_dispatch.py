"""Tests for project-local CLI resolution and shared identity recovery."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class ProjectContextDispatchTests(unittest.TestCase):
    def test_windows_root_entrypoint_rejects_calls_outside_a_project(self) -> None:
        source = (ROOT / "quantvex.cmd").read_text(encoding="utf-8")
        self.assertIn("set \"QV_SEARCH=%CD%\"", source)
        self.assertIn(":QV_NO_PROJECT", source)
        self.assertNotIn("goto QV_USE_LOCAL_ROOT", source)

    def test_posix_root_entrypoint_has_no_installation_fallback(self) -> None:
        source = (ROOT / "quantvex").read_text(encoding="utf-8")
        self.assertIn("SEARCH_DIR=$(pwd -P)", source)
        self.assertIn("QuantVex could not identify a project", source)
        self.assertNotIn("CALLER_ROOT", source)

    def test_native_launchers_require_their_current_project(self) -> None:
        windows = (ROOT / "core/launcher/windows/quantvex.ps1").read_text(encoding="utf-8-sig")
        posix = (ROOT / "core/launcher/posix/quantvex").read_text(encoding="utf-8")
        self.assertIn("ensure_identity.ps1", windows)  # recovery-only path
        self.assertIn("Normal startup reuses the saved platform profile", windows)
        self.assertNotIn("Get-QVSystemInfo", windows)
        self.assertIn("QuantVex can only run from within its own project directory", windows)
        self.assertIn("ensure_identity.sh", posix)  # recovery-only path
        self.assertIn("Reuse the saved platform profile on normal startup", posix)
        self.assertNotIn('sh "$IDENTITY_HELPER" "$ROOT"\\nSETUP_ORCHESTRATOR', posix)
        self.assertIn("QuantVex can only run from within its own project directory", posix)

    def test_setup_does_not_register_a_global_command_or_modify_user_path(self) -> None:
        windows_setup = (ROOT / "core/control_center/system/setup/setup.ps1").read_text(encoding="utf-8-sig")
        posix_setup = (ROOT / "core/control_center/system/setup/setup.sh").read_text(encoding="utf-8")
        windows_launcher = (ROOT / "core/launcher/windows/quantvex.ps1").read_text(encoding="utf-8-sig")
        posix_launcher = (ROOT / "core/launcher/posix/quantvex").read_text(encoding="utf-8")
        self.assertNotIn("SetEnvironmentVariable", windows_setup)
        self.assertNotIn("cli_registration", windows_setup)
        self.assertNotIn("Register-QVCLI", windows_setup)
        self.assertNotIn("qv_register_cli", posix_setup)
        self.assertNotIn("cli_registration", windows_launcher)
        self.assertNotIn("cli_registration", posix_launcher)
        self.assertFalse((ROOT / "core/control_center/system/setup/project_detection/cli_registration.psm1").exists())
        self.assertFalse((ROOT / "core/control_center/system/setup/project_detection/cli_registration.sh").exists())
    def test_identity_recovery_uses_setup_without_global_cli_registration(self) -> None:
        windows_helper = (ROOT / "core/launcher/identity/ensure_identity.ps1").read_text(encoding="utf-8")
        posix_helper = (ROOT / "core/launcher/identity/ensure_identity.sh").read_text(encoding="utf-8")
        windows_setup = (ROOT / "core/control_center/system/setup/setup.ps1").read_text(encoding="utf-8-sig")
        posix_setup = (ROOT / "core/control_center/system/setup/setup.sh").read_text(encoding="utf-8")
        self.assertIn("-IdentityOnly", windows_helper)
        self.assertIn("--identity-only", posix_helper)
        self.assertIn("if ($IdentityOnly) { exit 0 }", windows_setup)
        self.assertIn('if [ "$IDENTITY_ONLY" -eq 1 ]; then exit 0; fi', posix_setup)


if __name__ == "__main__":
    unittest.main()