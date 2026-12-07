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

    def test_single_bootstrap_contains_windows_and_posix_entrypoints(self) -> None:
        source = (PROJECT_ROOT / "setup.cmd").read_text(encoding="utf-8")
        self.assertTrue(source.startswith(": <<'QV_POSIX'"))
        self.assertIn("@echo off", source)
        self.assertIn("robocopy", source.lower()) if False else self.assertIn(
            "Move-Item -LiteralPath", source
        )
        self.assertIn("# POSIX shells execute this section", source)
        readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
        cli_reference = (PROJECT_ROOT / "dev" / "CLI_COMMANDS.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("sh ./setup.cmd", readme)
        self.assertIn("sh ./setup.cmd", cli_reference)
        self.assertIn("not yet supported or verified", readme)
        self.assertIn("not yet supported or verified", cli_reference)
        self.assertIn("find_python()", source)
        self.assertIn('"$PYTHON" "$TARGET_CLI" setup', source)
        self.assertIn(".bootstrap-relocated", source)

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
                    (source / ".git" / "config").write_text(
                        "[core]\n", encoding="utf-8"
                    )
                    stub = source / "application" / "control_center" / "quantvex.cmd"
                    stub.write_text(
                        "@echo off\r\n"
                        'if /I not "%~1"=="setup" exit /b 9\r\n'
                        r'for %%I in ("%~dp0..\..") do set "QV_ROOT=%%~fI"'
                        "\r\n"
                        r'if not exist "%QV_ROOT%\data\registration" '
                        r'mkdir "%QV_ROOT%\data\registration"'
                        "\r\n"
                        r'echo {"installation":{"type":"user"}}>'
                        r'"%QV_ROOT%\data\registration\installation.json"'
                        "\r\nexit /b 0\r\n",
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
                    self.assertFalse((parent / "setup.cmd").exists())
                    self.assertFalse((parent / "setup").exists())
                    self.assertFalse((parent / "setup.ps1").exists())

    @unittest.skipUnless(os.name == "nt", "Windows CMD and PowerShell are required")
    @unittest.skipUnless(os.name == "nt", "Windows CMD and PowerShell are required")
    def test_destination_collision_is_rejected_without_overwrite(self) -> None:
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="bootstrap-collision-", dir=TEMP_ROOT
        ) as temporary:
            parent = Path(temporary)
            source = parent / "QuantVex-main"
            control_center = source / "application" / "control_center"
            control_center.mkdir(parents=True)
            (source / "README.md").write_text("source README", encoding="utf-8")
            (parent / "README.md").write_text("user-owned README", encoding="utf-8")
            shutil.copy2(PROJECT_ROOT / "setup.cmd", source / "setup.cmd")
            (control_center / "quantvex.cmd").write_text(
                "@echo off\r\nexit /b 0\r\n", encoding="utf-8"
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

            self.assertEqual(result.returncode, 3, msg=result.stdout + result.stderr)
            self.assertEqual((parent / "README.md").read_text(), "user-owned README")
            self.assertEqual((source / "README.md").read_text(), "source README")
            self.assertTrue((source / "setup.cmd").is_file())
            self.assertFalse((parent / "application").exists())

    def test_failed_setup_retains_retry_bootstrap_and_source(self) -> None:
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="bootstrap-failure-", dir=TEMP_ROOT
        ) as temporary:
            parent = Path(temporary)
            source = parent / "QuantVex"
            (source / "application" / "control_center").mkdir(parents=True)
            (source / "README.md").write_text("# QuantVex fixture\n", encoding="utf-8")
            shutil.copy2(PROJECT_ROOT / "setup.cmd", source / "setup.cmd")
            (source / "application" / "control_center" / "quantvex.cmd").write_text(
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
                (parent / "data" / "registration" / ".bootstrap-relocated").is_file()
            )
            self.assertTrue(
                (parent / "application" / "control_center" / "quantvex.cmd").is_file()
            )
            self.assertTrue(source.exists())
            self.assertIn("retry with", result.stdout.lower())

    @unittest.skipUnless(os.name == "nt", "Windows CMD and PowerShell are required")
    def test_retry_after_setup_failure_finishes_in_place_and_cleans_source(
        self,
    ) -> None:
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="bootstrap-retry-", dir=TEMP_ROOT
        ) as temporary:
            parent = Path(temporary)
            source = parent / "QuantVex-main"
            control_center = source / "application" / "control_center"
            control_center.mkdir(parents=True)
            (source / "README.md").write_text("# QuantVex fixture\n", encoding="utf-8")
            shutil.copy2(PROJECT_ROOT / "setup.cmd", source / "setup.cmd")
            stub = control_center / "quantvex.cmd"
            stub.write_text(
                "@echo off\r\n"
                'if /I not "%~1"=="setup" exit /b 9\r\n'
                r'for %%I in ("%~dp0..\..") do set "QV_ROOT=%%~fI"'
                "\r\n"
                'if not exist "%QV_ROOT%\\data\\registration\\first-attempt" '
                ' (echo first>"%QV_ROOT%\\data\\registration\\first-attempt" '
                " & exit /b 7)\r\n"
                r'echo {"installation":{"type":"user"}}>'
                r'"%QV_ROOT%\data\registration\installation.json"'
                "\r\nexit /b 0\r\n",
                encoding="utf-8",
            )
            first = subprocess.run(
                ["cmd.exe", "/d", "/c", str(source / "setup.cmd")],
                input="Y\r\n",
                text=True,
                capture_output=True,
                cwd=parent,
                timeout=30,
                check=False,
            )
            self.assertEqual(first.returncode, 7, msg=first.stdout + first.stderr)
            self.assertTrue((parent / "setup.cmd").is_file())

            retry = subprocess.run(
                ["cmd.exe", "/d", "/c", str(parent / "setup.cmd")],
                text=True,
                capture_output=True,
                cwd=parent,
                timeout=30,
                check=False,
            )
            self.assertEqual(retry.returncode, 0, msg=retry.stdout + retry.stderr)
            self.assertFalse((parent / "setup.cmd").exists())
            self.assertFalse(
                (parent / "data" / "registration" / ".bootstrap-relocated").exists()
            )
            deadline = time.monotonic() + 5
            while source.exists() and time.monotonic() < deadline:
                time.sleep(0.1)
            self.assertFalse(source.exists())

    @unittest.skipUnless(os.name == "nt", "Windows CMD is required")
    def test_existing_installation_runs_setup_in_place_and_keeps_bootstrap(
        self,
    ) -> None:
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
                r'for %%I in ("%~dp0..\..") do set "QV_ROOT=%%~fI"'
                "\r\n"
                r'echo setup-ran>"%QV_ROOT%\setup-ran.txt"'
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
