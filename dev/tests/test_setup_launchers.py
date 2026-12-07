import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONTROL_CENTER = PROJECT_ROOT / "application" / "control_center"
TEMP_ROOT = PROJECT_ROOT / "dev" / "tmp"
sys.path.insert(0, str(CONTROL_CENTER))


class QuantVexSetupBootstrapTests(unittest.TestCase):
    def test_project_has_exactly_one_root_bootstrap(self) -> None:
        self.assertTrue((PROJECT_ROOT / "setup.cmd").is_file())
        self.assertFalse((PROJECT_ROOT / "setup").exists())
        self.assertFalse((PROJECT_ROOT / "setup.ps1").exists())

    def test_single_bootstrap_has_no_parent_relocation_logic(self) -> None:
        source = (PROJECT_ROOT / "setup.cmd").read_text(encoding="utf-8")
        self.assertTrue(source.startswith(": <<'QV_POSIX'"))
        self.assertIn("@echo off", source)
        self.assertIn("# POSIX shells execute this section", source)
        self.assertIn("find_python()", source)
        self.assertIn('"$PYTHON" "$CLI" setup', source)
        self.assertIn("Never move project contents or touch parent folders.", source)
        self.assertNotIn("QV_TARGET", source)
        self.assertNotIn(".bootstrap-relocated", source)
        self.assertNotIn("Move-Item", source)
        self.assertNotIn('TARGET=$(dirname "$PROJECT_ROOT")', source)

    def test_update_policy_manages_only_the_single_bootstrap(self) -> None:
        policy_path = (
            PROJECT_ROOT
            / "application"
            / "environment"
            / "manifests"
            / "update_manifest.json"
        )
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
        self.assertIn("setup.cmd", policy["managed_roots"])
        self.assertIn("setup.cmd", policy["exclude_paths"])
        self.assertNotIn("setup", policy["managed_roots"])
        self.assertNotIn("setup.ps1", policy["managed_roots"])

    @unittest.skipUnless(os.name == "nt", "Windows CMD and PowerShell are required")
    def test_clone_and_zip_folder_names_stay_in_place(self) -> None:
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        launcher_source = PROJECT_ROOT / "setup.cmd"

        for folder_name in ("QuantVex", "QuantVex-main"):
            with self.subTest(folder_name=folder_name):
                with tempfile.TemporaryDirectory(
                    prefix="bootstrap-in-place-", dir=TEMP_ROOT
                ) as temporary:
                    parent = Path(temporary)
                    source = parent / folder_name
                    control_center = source / "application" / "control_center"
                    control_center.mkdir(parents=True)
                    (source / ".git").mkdir()
                    (source / ".git" / "config").write_text(
                        "[core]\n", encoding="utf-8"
                    )
                    (source / "README.md").write_text(
                        "# QuantVex fixture\n", encoding="utf-8"
                    )
                    shutil.copy2(launcher_source, source / "setup.cmd")
                    stub = control_center / "quantvex.cmd"
                    stub.write_text(
                        "@echo off\r\n"
                        'if /I not "%~1"=="setup" exit /b 9\r\n'
                        r'for %%I in ("%~dp0..\\..") do set "QV_ROOT=%%~fI"'
                        "\r\n"
                        r'if not exist "%QV_ROOT%\\data\\registration" '
                        r'mkdir "%QV_ROOT%\\data\\registration"'
                        "\r\n"
                        r'echo {"installation":{"type":"user"}}>'
                        r'"%QV_ROOT%\\data\\registration\\installation.json"'
                        "\r\nexit /b 0\r\n",
                        encoding="utf-8",
                    )
                    sibling = parent / "hermes-agent-0.23.6"
                    sibling.mkdir()
                    (sibling / "keep.txt").write_text("untouched", encoding="utf-8")

                    result = subprocess.run(
                        ["cmd.exe", "/d", "/c", str(source / "setup.cmd")],
                        text=True,
                        capture_output=True,
                        cwd=parent,
                        timeout=30,
                        check=False,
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
                        (
                            source / "application" / "control_center" / "quantvex.cmd"
                        ).is_file()
                    )
                    self.assertTrue(
                        (
                            source / "data" / "registration" / "installation.json"
                        ).is_file()
                    )
                    self.assertTrue((sibling / "keep.txt").is_file())
                    self.assertFalse((parent / "application").exists())
                    self.assertFalse((parent / ".git").exists())
                    deadline = time.monotonic() + 5
                    while (
                        source / "setup.cmd"
                    ).exists() and time.monotonic() < deadline:
                        time.sleep(0.1)
                    self.assertFalse((source / "setup.cmd").exists())

    @unittest.skipUnless(os.name == "nt", "Windows CMD is required")
    def test_failed_setup_keeps_project_and_bootstrap_for_retry(self) -> None:
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="bootstrap-failure-", dir=TEMP_ROOT
        ) as temporary:
            parent = Path(temporary)
            project = parent / "QuantVex"
            control_center = project / "application" / "control_center"
            control_center.mkdir(parents=True)
            (project / "README.md").write_text("# QuantVex fixture\n", encoding="utf-8")
            shutil.copy2(PROJECT_ROOT / "setup.cmd", project / "setup.cmd")
            (control_center / "quantvex.cmd").write_text(
                '@echo off\r\nif /I not "%~1"=="setup" exit /b 9\r\nexit /b 7\r\n',
                encoding="utf-8",
            )
            sibling = parent / "sibling"
            sibling.mkdir()
            result = subprocess.run(
                ["cmd.exe", "/d", "/c", str(project / "setup.cmd")],
                text=True,
                capture_output=True,
                cwd=parent,
                timeout=30,
                check=False,
            )
            self.assertEqual(result.returncode, 7, msg=result.stdout + result.stderr)
            self.assertTrue(project.is_dir())
            self.assertTrue((project / "setup.cmd").is_file())
            self.assertTrue(
                (project / "application" / "control_center" / "quantvex.cmd").is_file()
            )
            self.assertTrue(sibling.is_dir())
            self.assertFalse((parent / "application").exists())

    @unittest.skipUnless(os.name == "nt", "Windows CMD is required")
    def test_existing_installation_runs_in_place_and_keeps_bootstrap(self) -> None:
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="bootstrap-existing-", dir=TEMP_ROOT
        ) as temporary:
            parent = Path(temporary)
            project = parent / "QuantVex"
            control_center = project / "application" / "control_center"
            control_center.mkdir(parents=True)
            registration = project / "data" / "registration"
            registration.mkdir(parents=True)
            (project / "README.md").write_text("# Existing install\n", encoding="utf-8")
            (registration / "installation.json").write_text(
                '{"installation":{"type":"user"}}', encoding="utf-8"
            )
            shutil.copy2(PROJECT_ROOT / "setup.cmd", project / "setup.cmd")
            (control_center / "quantvex.cmd").write_text(
                "@echo off\r\n"
                r'for %%I in ("%~dp0..\\..") do set "QV_ROOT=%%~fI"'
                "\r\n"
                r'echo setup-ran>"%QV_ROOT%\\setup-ran.txt"'
                "\r\nexit /b 0\r\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                ["cmd.exe", "/d", "/c", str(project / "setup.cmd")],
                text=True,
                capture_output=True,
                cwd=parent,
                timeout=30,
                check=False,
            )
            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertTrue(project.is_dir())
            self.assertTrue((project / "setup-ran.txt").is_file())
            self.assertTrue((project / "setup.cmd").is_file())
            self.assertFalse((parent / "application").exists())

    def test_permanent_cli_launcher_remains_available(self) -> None:
        launcher = CONTROL_CENTER / "quantvex.cmd"
        self.assertTrue(launcher.is_file())
        source = launcher.read_text(encoding="utf-8")
        self.assertIn('set "PYTHONDONTWRITEBYTECODE=1"', source)
        self.assertIn('set "QV_CLI=%~dp0cli.py"', source)


if __name__ == "__main__":
    unittest.main()
