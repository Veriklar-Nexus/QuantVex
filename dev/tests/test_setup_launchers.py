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
    def test_all_platform_bootstraps_remain_in_source_project(self) -> None:
        for name in ("setup", "setup.cmd", "setup.ps1"):
            with self.subTest(name=name):
                self.assertTrue((PROJECT_ROOT / name).is_file())

    def test_posix_bootstrap_uses_installation_manifest_for_first_run(self) -> None:
        source = (PROJECT_ROOT / "setup").read_text(encoding="utf-8")
        self.assertIn("data/registration/installation.json", source)
        self.assertIn('if "$PYTHON" "$CLI" setup; then', source)
        for name in ("setup", "setup.cmd", "setup.ps1"):
            self.assertIn(f'"$PROJECT_ROOT/{name}"', source)

    def test_powershell_bootstrap_delegates_to_shared_windows_launcher(self) -> None:
        source = (PROJECT_ROOT / "setup.ps1").read_text(encoding="utf-8")
        self.assertIn('Join-Path $PSScriptRoot "setup.cmd"', source)
        self.assertIn("& $CmdLauncher", source)
        self.assertIn("exit $LASTEXITCODE", source)

    def test_windows_bootstrap_routes_fresh_source_to_relocation(self) -> None:
        source = (PROJECT_ROOT / "setup.cmd").read_text(encoding="utf-8")
        manifest_check = (
            r'if exist "%QV_SOURCE%data\registration\installation.json" '
            r"goto :project_root"
        )
        self.assertIn(manifest_check, source)
        self.assertIn("goto :relocate", source)
        self.assertIn("robocopy", source)
        self.assertIn("Get-ChildItem -LiteralPath $src -Force", source)
        self.assertIn('if not "%QV_SETUP_RESULT%"=="0"', source)
        for name in ("setup", "setup.cmd", "setup.ps1"):
            self.assertIn(name, source)

    @unittest.skipUnless(os.name == "nt", "Windows CMD and robocopy are required")
    def test_zip_and_clone_folder_names_relocate_to_parent(self) -> None:
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        launcher_source = PROJECT_ROOT / "setup.cmd"

        for folder_name in ("QuantVex-main", "QuantVex"):
            with self.subTest(folder_name=folder_name):
                with tempfile.TemporaryDirectory(
                    prefix="bootstrap-relocation-", dir=TEMP_ROOT
                ) as temporary:
                    parent = Path(temporary)
                    source = parent / folder_name
                    (source / "application" / "control_center").mkdir(parents=True)
                    (source / ".git").mkdir()
                    (source / "README.md").write_text(
                        "# QuantVex fixture\n", encoding="utf-8"
                    )
                    shutil.copy2(launcher_source, source / "setup.cmd")
                    (source / "setup").write_text("#!/bin/sh\n", encoding="utf-8")
                    (source / "setup.ps1").write_text("# fixture\n", encoding="utf-8")
                    (source / ".git" / "config").write_text(
                        "[core]\n", encoding="utf-8"
                    )

                    stub = source / "application" / "control_center" / "quantvex.cmd"
                    stub_lines = [
                        "@echo off",
                        'if /I not "%~1"=="setup" exit /b 9',
                        r'for %%I in ("%~dp0..\..") do set "QV_ROOT=%%~fI"',
                        (
                            r'if not exist "%QV_ROOT%\data\registration" '
                            r'mkdir "%QV_ROOT%\data\registration"'
                        ),
                        (
                            r'echo {"installation":{"type":"user"}}>'
                            r'"%QV_ROOT%\data\registration\installation.json"'
                        ),
                        "exit /b 0",
                    ]
                    stub.write_text("\r\n".join(stub_lines) + "\r\n", encoding="utf-8")

                    result = subprocess.run(
                        ["cmd.exe", "/d", "/c", str(source / "setup.cmd")],
                        input="Y\r\n",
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
                        (
                            parent / "application" / "control_center" / "quantvex.cmd"
                        ).is_file()
                    )
                    self.assertTrue(
                        (
                            parent / "data" / "registration" / "installation.json"
                        ).is_file()
                    )
                    self.assertTrue((parent / ".git" / "config").is_file())

                    deadline = time.monotonic() + 8
                    while source.exists() and time.monotonic() < deadline:
                        time.sleep(0.1)
                    self.assertFalse(
                        source.exists(), "nested source folder was not cleaned up"
                    )
                    for name in ("setup", "setup.cmd", "setup.ps1"):
                        self.assertFalse(
                            (parent / name).exists(),
                            f"{name} remained after first-run setup",
                        )

    @unittest.skipUnless(os.name == "nt", "Windows CMD and robocopy are required")
    def test_failed_setup_keeps_retry_launcher_in_relocated_root(self) -> None:
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="bootstrap-failure-", dir=TEMP_ROOT
        ) as temporary:
            parent = Path(temporary)
            source = parent / "QuantVex"
            (source / "application" / "control_center").mkdir(parents=True)
            (source / "README.md").write_text("# QuantVex fixture\n", encoding="utf-8")
            shutil.copy2(PROJECT_ROOT / "setup.cmd", source / "setup.cmd")
            stub = source / "application" / "control_center" / "quantvex.cmd"
            stub.write_text(
                '@echo off\r\nif /I not "%~1"=="setup" exit /b 9\r\nexit /b 7\r\n',
                encoding="utf-8",
            )

            result = subprocess.run(
                ["cmd.exe", "/d", "/c", str(source / "setup.cmd")],
                input="Y\r\n",
                text=True,
                capture_output=True,
                cwd=parent,
                timeout=30,
                check=False,
            )
            self.assertEqual(result.returncode, 7, msg=result.stdout + result.stderr)
            self.assertTrue((parent / "setup.cmd").is_file())
            self.assertTrue(
                (parent / "application" / "control_center" / "quantvex.cmd").is_file()
            )
            self.assertTrue(source.exists())
            self.assertIn("retry by running", result.stdout.lower())

    @unittest.skipUnless(os.name == "nt", "Windows CMD is required")
    def test_existing_installation_runs_setup_in_place(self) -> None:
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="bootstrap-existing-", dir=TEMP_ROOT
        ) as temporary:
            parent = Path(temporary)
            project = parent / "QuantVex"
            control_center = project / "application" / "control_center"
            control_center.mkdir(parents=True)
            (project / "data" / "registration").mkdir(parents=True)
            (project / "README.md").write_text("# Existing install\n", encoding="utf-8")
            (project / "data" / "registration" / "installation.json").write_text(
                '{"installation":{"type":"user"}}', encoding="utf-8"
            )
            shutil.copy2(PROJECT_ROOT / "setup.cmd", project / "setup.cmd")
            (control_center / "quantvex.cmd").write_text(
                "@echo off\r\n"
                'for %%I in ("%~dp0..\\..") do set "QV_ROOT=%%~fI"\r\n'
                'echo setup-ran>"%QV_ROOT%\\setup-ran.txt"\r\n'
                "exit /b 0\r\n",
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
            self.assertTrue(project.exists())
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
