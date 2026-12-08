import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONTROL_CENTER = PROJECT_ROOT / "application" / "control_center"
TEMP_ROOT = PROJECT_ROOT / "dev" / "tmp"
sys.path.insert(0, str(CONTROL_CENTER))

# Minimal cli.py for test projects
MINIMAL_CLI_PY = '''"""Minimal QuantVex CLI for testing."""
from __future__ import annotations
import sys
from pathlib import Path

def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "status":
        print("[OK] QuantVex environment: Ready")
        return 0
    return 1

if __name__ == "__main__":
    sys.exit(main())
'''


def get_test_python() -> Path | None:
    """Get the Python executable available to the test runner."""
    # First, check for existing bundled runtime
    bundled = (
        PROJECT_ROOT
        / "application"
        / "environment"
        / "python"
        / "cpython-3.14.10-windows-x86_64-none"
        / "python.exe"
    )
    if bundled.is_file():
        return bundled

    # Fall back to system Python
    return Path(sys.executable)


class QuantVexSetupBootstrapTests(unittest.TestCase):
    def test_project_has_universal_bootstrap_files(self) -> None:
        """Project should have bootstrap.cmd (Windows), bootstrap, bootstrap.py."""
        self.assertTrue(
            (PROJECT_ROOT / "bootstrap.cmd").is_file(), "bootstrap.cmd missing"
        )
        self.assertTrue(
            (PROJECT_ROOT / "bootstrap").is_file(), "bootstrap (POSIX) missing"
        )
        self.assertTrue(
            (PROJECT_ROOT / "bootstrap.py").is_file(), "bootstrap.py missing"
        )
        # Old setup.cmd should not exist
        self.assertFalse(
            (PROJECT_ROOT / "setup.cmd").exists(), "Old setup.cmd should not exist"
        )
        self.assertFalse(
            (PROJECT_ROOT / "setup.ps1").exists(), "setup.ps1 should not exist"
        )

    def test_bootstrap_cmd_is_windows_batch(self) -> None:
        """bootstrap.cmd should be a valid Windows batch file."""
        source = (PROJECT_ROOT / "bootstrap.cmd").read_text(encoding="utf-8")
        self.assertTrue(
            source.startswith("@echo off"), "bootstrap.cmd should start with @echo off"
        )
        self.assertIn("QUANTVEX_PROJECT_ROOT", source)
        self.assertIn("BOOTSTRAP_PYTHON", source)
        self.assertIn("bootstrap.py", source)
        # Should not have parent relocation logic
        self.assertNotIn("QV_TARGET", source)
        self.assertNotIn(".bootstrap-relocated", source)
        self.assertNotIn("Move-Item", source)

    def test_bootstrap_posix_is_shell_script(self) -> None:
        """bootstrap should be a valid POSIX shell script."""
        source = (PROJECT_ROOT / "bootstrap").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("#!/bin/sh"), "bootstrap should have shebang")
        self.assertIn("QUANTVEX_PROJECT_ROOT", source)
        self.assertIn("BOOTSTRAP_PYTHON", source)
        self.assertIn("bootstrap.py", source)
        # Should not have parent relocation logic
        self.assertNotIn("QV_TARGET", source)
        self.assertNotIn(".bootstrap-relocated", source)

    def test_bootstrap_py_is_python_module(self) -> None:
        """bootstrap.py should be a valid Python module with main entry point."""
        source = (PROJECT_ROOT / "bootstrap.py").read_text(encoding="utf-8")
        self.assertTrue(
            source.startswith("#!/usr/bin/env python3"),
            "bootstrap.py should have Python shebang",
        )
        self.assertIn("def main()", source)
        self.assertIn("run_bootstrap", source)
        self.assertIn("provision_component", source)
        self.assertIn("create_virtual_environment", source)
        self.assertIn("install_dependencies", source)

    def test_update_policy_manages_bootstrap_files(self) -> None:
        """Update policy should manage the new bootstrap files."""
        policy_path = (
            PROJECT_ROOT
            / "application"
            / "environment"
            / "manifests"
            / "update_manifest.json"
        )
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
        # New bootstrap files should be managed
        self.assertIn("bootstrap.cmd", policy["managed_roots"])
        self.assertIn("bootstrap", policy["managed_roots"])
        self.assertIn("bootstrap.py", policy["managed_roots"])
        # Old setup.cmd should not be managed
        self.assertNotIn("setup.cmd", policy["managed_roots"])
        self.assertNotIn("setup.ps1", policy["managed_roots"])
        # quantvex.cmd removed - redundant with bootstrap.cmd
        self.assertNotIn("quantvex.cmd", policy["managed_roots"])
        self.assertIn("CONTRIBUTING.md", policy["managed_roots"])

    def test_permanent_cli_launcher_remains_available(self) -> None:
        """The permanent CLI launcher in control_center should exist."""
        launcher = CONTROL_CENTER / "quantvex.cmd"
        self.assertTrue(launcher.is_file())
        source = launcher.read_text(encoding="utf-8")
        self.assertIn('set "PYTHONDONTWRITEBYTECODE=1"', source)
        self.assertIn('set "QV_CLI=%~dp0cli.py"', source)

    def _create_test_project(self, parent: Path, folder_name: str) -> Path:
        """Create a minimal test project structure."""
        source = parent / folder_name
        control_center = source / "application" / "control_center"
        control_center.mkdir(parents=True)
        (source / ".git").mkdir()
        (source / ".git" / "config").write_text("[core]\n", encoding="utf-8")
        (source / "README.md").write_text("# QuantVex fixture\n", encoding="utf-8")
        # Copy bootstrap files
        shutil.copy2(PROJECT_ROOT / "bootstrap.cmd", source / "bootstrap.cmd")
        shutil.copy2(PROJECT_ROOT / "bootstrap", source / "bootstrap")
        shutil.copy2(PROJECT_ROOT / "bootstrap.py", source / "bootstrap.py")
        # Copy manifests
        manifests_src = PROJECT_ROOT / "application" / "environment" / "manifests"
        manifests_dst = source / "application" / "environment" / "manifests"
        manifests_dst.mkdir(parents=True)
        for mf in manifests_src.iterdir():
            shutil.copy2(mf, manifests_dst / mf.name)
        # Create minimal cli.py for project detection
        (control_center / "cli.py").write_text(MINIMAL_CLI_PY, encoding="utf-8")
        return source

    @unittest.skipUnless(os.name == "nt", "Windows CMD and PowerShell are required")
    def test_clone_and_zip_folder_names_stay_in_place(self) -> None:
        """Test that bootstrap files work when project is in different folder names."""
        python_exe = get_test_python()
        if python_exe is None:
            self.skipTest(
                "No Python available for testing (need bundled or system Python)"
            )

        TEMP_ROOT.mkdir(parents=True, exist_ok=True)

        for folder_name in ("QuantVex", "QuantVex-main"):
            with self.subTest(folder_name=folder_name):
                with tempfile.TemporaryDirectory(
                    prefix="bootstrap-in-place-", dir=TEMP_ROOT
                ) as temporary:
                    parent = Path(temporary)
                    source = self._create_test_project(parent, folder_name)
                    sibling = parent / "hermes-agent-0.23.6"
                    sibling.mkdir()
                    (sibling / "keep.txt").write_text("untouched", encoding="utf-8")

                    # Run bootstrap.py directly with existing Python
                    env = os.environ.copy()
                    env["QUANTVEX_PROJECT_ROOT"] = str(source)
                    result = subprocess.run(
                        [
                            str(python_exe),
                            "-B",
                            "-s",
                            "-I",
                            str(source / "bootstrap.py"),
                        ],
                        text=True,
                        capture_output=True,
                        cwd=parent,
                        timeout=60,
                        check=False,
                        env=env,
                    )
                    self.assertEqual(
                        result.returncode,
                        0,
                        msg=f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}",
                    )
                    self.assertTrue(
                        source.is_dir(), "project directory was moved or removed"
                    )
                    self.assertTrue((source / ".git" / "config").is_file())
                    self.assertTrue(
                        (source / "application" / "control_center" / "cli.py").is_file()
                    )
                    self.assertTrue((sibling / "keep.txt").is_file())
                    self.assertFalse((parent / "application").exists())
                    self.assertFalse((parent / ".git").exists())

    @unittest.skipUnless(os.name == "nt", "Windows CMD is required")
    def test_corrupt_runtime_is_repaired_without_moving_project(self) -> None:
        """Test that a damaged runtime is repaired without moving project files."""
        python_exe = get_test_python()
        if python_exe is None:
            self.skipTest(
                "No Python available for testing (need bundled or system Python)"
            )

        TEMP_ROOT.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory(
            prefix="bootstrap-failure-", dir=TEMP_ROOT
        ) as temporary:
            parent = Path(temporary)
            project = self._create_test_project(parent, "QuantVex")
            # Corrupt the Python runtime; bootstrap should replace it
            # from the verified archive.
            python_exe_path = (
                project
                / "application"
                / "environment"
                / "python"
                / "cpython-3.14.10-windows-x86_64-none"
                / "python.exe"
            )
            if python_exe_path.is_file():
                python_exe_path.write_bytes(b"corrupted")
            sibling = parent / "sibling"
            sibling.mkdir()
            # Run bootstrap.py with the current interpreter.
            # It should recover the runtime while keeping all project files in place.
            env = os.environ.copy()
            env["QUANTVEX_PROJECT_ROOT"] = str(project)
            result = subprocess.run(
                [
                    str(python_exe),
                    "-B",
                    "-s",
                    "-I",
                    str(project / "bootstrap.py"),
                ],
                text=True,
                capture_output=True,
                cwd=parent,
                timeout=60,
                check=False,
                env=env,
            )
            # Bootstrap should recover the damaged runtime from the
            # verified distribution.
            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertTrue(python_exe_path.is_file())
            self.assertGreater(python_exe_path.stat().st_size, 1024)
            self.assertTrue(project.is_dir())
            self.assertTrue((project / "bootstrap.cmd").is_file())
            self.assertTrue((project / "bootstrap").is_file())
            self.assertTrue((project / "bootstrap.py").is_file())
            self.assertTrue(sibling.is_dir())
            self.assertFalse((parent / "application").exists())

    @unittest.skipUnless(os.name == "nt", "Windows CMD is required")
    def test_existing_installation_runs_in_place_and_keeps_bootstrap(self) -> None:
        """Test that bootstrap works on existing installation."""
        python_exe = get_test_python()
        if python_exe is None:
            self.skipTest(
                "No Python available for testing (need bundled or system Python)"
            )

        TEMP_ROOT.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory(
            prefix="bootstrap-existing-", dir=TEMP_ROOT
        ) as temporary:
            parent = Path(temporary)
            project = self._create_test_project(parent, "QuantVex")
            registration = project / "data" / "registration"
            registration.mkdir(parents=True)
            (registration / "installation.json").write_text(
                '{"installation":{"type":"user"}}', encoding="utf-8"
            )
            # Run bootstrap.py with existing Python
            env = os.environ.copy()
            env["QUANTVEX_PROJECT_ROOT"] = str(project)
            result = subprocess.run(
                [
                    str(python_exe),
                    "-B",
                    "-s",
                    "-I",
                    str(project / "bootstrap.py"),
                ],
                text=True,
                capture_output=True,
                cwd=parent,
                timeout=60,
                check=False,
                env=env,
            )
            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertTrue(project.is_dir())
            self.assertTrue((project / "bootstrap.cmd").is_file())
            self.assertTrue((project / "bootstrap").is_file())
            self.assertTrue((project / "bootstrap.py").is_file())
            self.assertFalse((parent / "application").exists())


if __name__ == "__main__":
    unittest.main()
