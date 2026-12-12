"""Architecture checks for the split, cross-platform runtime validators."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
VALIDATION = ROOT / "essentials" / "runtime" / "validation"


class RuntimeValidationLayoutTests(unittest.TestCase):
    def test_each_runtime_validator_has_powerShell_and_posix_implementations(self) -> None:
        pairs = (
            ("tools/executable_version",),
            ("python/python_runtime",),
            ("python/virtual_environment",),
            ("environment/environment_state",),
            ("environment/dependency_sync",),
        )
        for (stem,) in pairs:
            with self.subTest(validator=stem):
                self.assertTrue((VALIDATION / f"{stem}.psm1").is_file())
                self.assertTrue((VALIDATION / f"{stem}.sh").is_file())

    def test_bootstraps_load_the_split_modules(self) -> None:
        powershell = (ROOT / "essentials/runtime/bootstrap.ps1").read_text(encoding="utf-8-sig")
        posix = (ROOT / "essentials/runtime/bootstrap.sh").read_text(encoding="utf-8-sig")
        for path in (
            "tools\\executable_version.psm1",
            "python\\python_runtime.psm1",
            "python\\virtual_environment.psm1",
            "environment\\environment_state.psm1",
            "environment\\dependency_sync.psm1",
        ):
            self.assertIn(path, powershell)
        for path in (
            "tools/executable_version.sh",
            "python/python_runtime.sh",
            "python/virtual_environment.sh",
            "environment/environment_state.sh",
            "environment/dependency_sync.sh",
        ):
            self.assertIn(path, posix)

    def test_monolithic_runtime_validator_entry_points_are_retired(self) -> None:
        self.assertFalse((VALIDATION / "validators.psm1").exists())
        self.assertFalse((VALIDATION / "validators.sh").exists())

    def test_full_state_validation_is_available_on_both_platforms(self) -> None:
        powershell = (VALIDATION / "environment/environment_state.psm1").read_text(encoding="utf-8-sig")
        posix = (VALIDATION / "environment/environment_state.sh").read_text(encoding="utf-8-sig")
        self.assertIn("function Test-QVEnvironmentState", powershell)
        self.assertIn("qv_test_environment_state()", posix)


if __name__ == "__main__":
    unittest.main()
