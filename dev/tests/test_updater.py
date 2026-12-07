"""Tests for QuantVex release inventory, backup and safe update application."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONTROL_CENTER = PROJECT_ROOT / "application" / "control_center"
if str(CONTROL_CENTER) not in sys.path:
    sys.path.insert(0, str(CONTROL_CENTER))

from update import updater  # noqa: E402


class QuantVexUpdaterTests(unittest.TestCase):
    def _write_dev_installation(self, data_root: Path, commit: str = "b" * 40) -> None:
        registration = data_root / "registration"
        registration.mkdir(parents=True, exist_ok=True)
        (registration / "installation.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "installation": {
                        "type": "dev",
                        "version": "1.0.0",
                        "commit_id": commit,
                        "channel": "main",
                    },
                    "capabilities": {
                        "user_diagnostics": True,
                        "developer_diagnostics": True,
                        "development_tests": True,
                        "source_quality_checks": True,
                    },
                }
            ),
            encoding="utf-8",
        )

    def test_manifest_inventories_files_directories_symbols_and_config(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "application").mkdir()
            (root / "application" / "feature.py").write_text(
                "class Brain:\n    def think(self):\n        return True\n",
                encoding="utf-8",
            )
            (root / "application" / "settings.json").write_text(
                '{"enabled": true}\n', encoding="utf-8"
            )
            (root / "data").mkdir()
            (root / "data" / "private.json").write_text("{}", encoding="utf-8")
            policy = {
                "managed_roots": ["application"],
                "exclude_paths": ["data", "**/__pycache__"],
                "runtime": {"python_version": "3.14.10"},
                "dependencies": {},
                "tools": {},
            }

            manifest = updater.build_release_manifest(
                root, policy, channel="main", commit="a" * 40, version="abcdef123456"
            )

            paths = {item["path"] for item in manifest["files"]}
            self.assertEqual(
                paths, {"application/feature.py", "application/settings.json"}
            )
            self.assertIn("application", manifest["directories"])
            self.assertIn(
                "think", manifest["functions_and_classes"]["application/feature.py"]
            )
            self.assertIn(
                "Brain", manifest["functions_and_classes"]["application/feature.py"]
            )
            self.assertEqual(
                manifest["configuration_files"], ["application/settings.json"]
            )

    def test_backup_is_created_inside_data_and_never_contains_data(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "data"
            (root / "application").mkdir()
            (root / "application" / "core.py").write_text("core", encoding="utf-8")
            (data / "profiles").mkdir(parents=True)
            (data / "profiles" / "private.json").write_text("secret", encoding="utf-8")
            (root / ".git").mkdir()
            (root / ".git" / "config").write_text("git", encoding="utf-8")
            (root / "dev" / ".venv").mkdir(parents=True)
            (root / "dev" / ".venv" / "state").write_text("venv", encoding="utf-8")

            commit = "1ec9cdf99be0877afb2fb8e9f2d21b571577cc34"
            with patch.object(updater, "_local_git_commit", return_value=commit):
                backup = updater.create_backup(root, data)

            self.assertTrue(backup.is_file())
            self.assertEqual(backup.parent, data / "backup")
            self.assertRegex(
                backup.name,
                r"^pre_update_1ec9cdf99be0_\d{8}_\d{6}_\d{6}_[0-9a-f]{8}\.zip$",
            )
            with zipfile.ZipFile(backup) as archive:
                names = set(archive.namelist())
            self.assertIn("application/core.py", names)
            self.assertFalse(any(name.casefold().startswith("data/") for name in names))
            self.assertFalse(any(name.startswith(".git/") for name in names))
            self.assertFalse(any("/.venv/" in name for name in names))

    def test_apply_updates_managed_files_and_preserves_excluded_data(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "staged"
            source.mkdir()
            install = root / "install"
            (install / "application").mkdir(parents=True)
            (install / "application" / "old.py").write_text("old", encoding="utf-8")
            (install / "application" / "keep.py").write_text("old", encoding="utf-8")
            (install / "data").mkdir()
            (install / "data" / "user.json").write_text("user", encoding="utf-8")
            (install / "dev" / ".venv").mkdir(parents=True)
            (install / "dev" / ".venv" / "state").write_text("venv", encoding="utf-8")

            (source / "application").mkdir()
            (source / "application" / "keep.py").write_text("new", encoding="utf-8")
            (source / "application" / "new.py").write_text("added", encoding="utf-8")
            policy = {
                "managed_roots": ["application", "dev"],
                "exclude_paths": ["data", ".git", "**/.venv"],
            }
            manifest = updater.build_release_manifest(
                source, policy, channel="main", commit="b" * 40, version="test"
            )

            updater._apply_archive(source, install, manifest)

            self.assertFalse((install / "application" / "old.py").exists())
            self.assertEqual((install / "application" / "keep.py").read_text(), "new")
            self.assertEqual((install / "application" / "new.py").read_text(), "added")
            self.assertEqual((install / "data" / "user.json").read_text(), "user")
            self.assertEqual((install / "dev" / ".venv" / "state").read_text(), "venv")

    def test_update_policy_excludes_root_level_bootstrap_files(self) -> None:
        policy_path = (
            PROJECT_ROOT
            / "application"
            / "environment"
            / "manifests"
            / "update_manifest.json"
        )
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
        exclusions = policy["exclude_paths"]
        for name in ("setup", "setup.cmd", "setup.ps1"):
            with self.subTest(name=name):
                self.assertIn(name, exclusions)
                self.assertTrue(updater._is_excluded(name, exclusions))

    def test_manifest_exclusions_match_nested_environment_directories(self) -> None:
        patterns = ["**/.venv", "dev/tmp", "application/environment/packages/cache"]
        self.assertTrue(updater._is_excluded("dev/.venv/Lib/site.py", patterns))
        self.assertTrue(updater._is_excluded("dev/tmp/cache/file.bin", patterns))
        self.assertTrue(
            updater._is_excluded(
                "application/environment/packages/cache/a.whl", patterns
            )
        )
        self.assertTrue(updater._is_excluded("Data/anything.json", patterns))
        self.assertFalse(
            updater._is_excluded("application/control_center/cli.py", patterns)
        )

    def test_apply_preserves_excluded_managed_root_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "staged"
            source.mkdir()
            install = root / "install"
            install.mkdir()
            for name in ("setup", "setup.cmd", "setup.ps1"):
                (install / name).write_text("local bootstrap", encoding="utf-8")
            policy = {
                "managed_roots": ["setup.cmd"],
                "exclude_paths": ["setup.cmd"],
            }
            manifest = updater.build_release_manifest(
                source, policy, channel="main", commit="b" * 40, version="test"
            )

            updater._apply_archive(source, install, manifest)

            for name in ("setup", "setup.cmd", "setup.ps1"):
                self.assertEqual((install / name).read_text(), "local bootstrap")

    def test_manifest_cannot_claim_data_or_escape_project_root(self) -> None:
        with self.assertRaises(updater.UpdateError):
            updater._validate_policy_paths(["../outside"], [])
        with self.assertRaises(updater.UpdateError):
            updater._validate_policy_paths(["data"], [])
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(updater.UpdateError):
                updater._resolve_manifest_path(Path(temporary), "../outside.txt")
            with self.assertRaises(updater.UpdateError):
                updater._resolve_manifest_path(Path(temporary), "Data/profile.json")

    def test_archive_path_traversal_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            archive_path = Path(temporary) / "unsafe.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("quantvex-main/../outside.txt", "unsafe")
            with zipfile.ZipFile(archive_path) as archive:
                with self.assertRaises(updater.UpdateError):
                    updater._safe_archive_members(archive)

    def test_update_workflow_backs_up_then_updates_and_keeps_data(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            application = root / "application"
            (application / "environment" / "temp").mkdir(parents=True)
            (application / "core.py").write_text("old", encoding="utf-8")
            data = root / "data"
            (data / "settings").mkdir(parents=True)
            self._write_dev_installation(data)
            (data / "settings" / "user.json").write_text("user", encoding="utf-8")
            dev = root / "dev"
            dev.mkdir()
            layout = {
                "root": root,
                "dev_root": dev,
                "environment": application / "environment",
                "data_root": data,
            }
            policy = {
                "managed_roots": ["application"],
                "exclude_paths": ["data", ".git"],
                "runtime": {},
                "dependencies": {},
                "tools": {},
            }

            policy_content = json.dumps(policy)
            core_content = b"new"
            policy_bytes = policy_content.encode("utf-8")

            def git_blob(content: bytes) -> str:
                header = f"blob {len(content)}\0".encode("ascii")
                return hashlib.sha1(header + content).hexdigest()

            def make_archive(_commit: str, destination: Path) -> None:
                with zipfile.ZipFile(destination, "w") as archive:
                    archive.writestr("quantvex-main/application/core.py", core_content)
                    archive.writestr(
                        "quantvex-main/application/environment/manifests/update_manifest.json",
                        policy_bytes,
                    )

            trusted_tree_response = {
                "truncated": False,
                "tree": [
                    {
                        "path": "application/core.py",
                        "type": "blob",
                        "sha": git_blob(core_content),
                    },
                    {
                        "path": (
                            "application/environment/manifests/update_manifest.json"
                        ),
                        "type": "blob",
                        "sha": git_blob(policy_bytes),
                    },
                ],
            }
            request_count = 0

            def request_json(_url: str) -> dict:
                nonlocal request_count
                # The verified backup must exist before any update metadata is
                # fetched, not merely before the archive is applied.
                backups = list((data / "backup").glob("pre_update_*.zip"))
                self.assertEqual(len(backups), 1)
                request_count += 1
                return (
                    {"tree": {"sha": "f" * 40}}
                    if request_count == 1
                    else trusted_tree_response
                )

            with (
                patch.object(
                    updater,
                    "resolve_source",
                    return_value=("main", "c" * 40, "cccccccccccc"),
                ),
                patch.object(updater, "_request_json", side_effect=request_json),
                patch.object(updater, "_download_archive", side_effect=make_archive),
                patch.object(updater, "_reconcile_dependencies"),
            ):
                result = updater.perform_update(layout, development=True)

            self.assertEqual(result, 0)
            self.assertEqual((application / "core.py").read_text(), "new")
            self.assertEqual((data / "settings" / "user.json").read_text(), "user")
            backups = list((data / "backup").glob("pre_update_*.zip"))
            self.assertEqual(len(backups), 1)
            with zipfile.ZipFile(backups[0]) as archive:
                self.assertEqual(archive.read("application/core.py"), b"old")
                self.assertFalse(
                    any(
                        name.casefold().startswith("data/")
                        for name in archive.namelist()
                    )
                )
            manifests = list((data / "update" / "manifests").glob("main_*.json"))
            self.assertEqual(len(manifests), 1)

    def test_venv_is_reused_when_it_uses_the_release_python(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            base_python = root / "python" / "python.exe"
            base_python.parent.mkdir()
            base_python.touch()
            environment = root / "venv"
            venv_python = environment / "Scripts" / "python.exe"
            venv_python.parent.mkdir(parents=True)
            venv_python.touch()
            result = subprocess.CompletedProcess(
                [], 0, stdout=str(base_python.parent), stderr=""
            )
            with patch.object(updater, "_run", return_value=result) as run:
                updater._ensure_venv_runtime(
                    root / "uv.exe", environment, base_python, root
                )
            run.assert_called_once()

    def test_venv_is_rebuilt_when_its_base_python_changes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            base_python = root / "python-new" / "python.exe"
            base_python.parent.mkdir()
            base_python.touch()
            environment = root / "venv"
            venv_python = environment / "Scripts" / "python.exe"
            venv_python.parent.mkdir(parents=True)
            venv_python.touch()
            results = [
                subprocess.CompletedProcess(
                    [], 0, stdout=str(root / "python-old"), stderr=""
                ),
                subprocess.CompletedProcess([], 0, stdout="", stderr=""),
            ]
            with patch.object(updater, "_run", side_effect=results) as run:
                updater._ensure_venv_runtime(
                    root / "uv.exe", environment, base_python, root
                )
            self.assertEqual(run.call_count, 2)
            self.assertIn("--clear", run.call_args_list[1].args[0])

    def test_release_update_without_published_release_reports_current(self) -> None:
        output = __import__("io").StringIO()
        with (
            patch.object(
                updater,
                "perform_update",
                side_effect=updater.UpdateError(
                    "No official QuantVex release is published yet."
                ),
            ),
            patch.object(
                updater, "_experience", return_value=__import__("cli_experience")
            ),
            patch("sys.stdout", output),
        ):
            result = updater.main({"root": Path(".")})

        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue().strip(), "✓ QuantVex is already up to date.")

    def test_main_update_reports_current_checkout_without_creating_backup(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "data"
            data.mkdir()
            self._write_dev_installation(data, commit="f" * 40)
            dev = root / "dev"
            dev.mkdir()
            layout = {
                "root": root,
                "dev_root": dev,
                "environment": root / "application" / "environment",
                "data_root": data,
            }
            output = __import__("io").StringIO()
            commit = "f" * 40
            with (
                patch.object(
                    updater,
                    "resolve_source",
                    return_value=("main", commit, commit[:12]),
                ),
                patch.object(updater, "_local_git_commit", return_value=commit),
                patch.object(updater, "create_backup") as create_backup,
                patch.object(updater, "_request_json") as request_json,
                patch.object(
                    updater, "_experience", return_value=__import__("cli_experience")
                ),
                patch("sys.stdout", output),
            ):
                result = updater.perform_update(layout, development=True)

            self.assertEqual(result, 0)
            self.assertEqual(
                output.getvalue().strip(), "✓ QuantVex is already up to date."
            )
            create_backup.assert_not_called()
            request_json.assert_not_called()

    def test_update_stops_if_pre_update_backup_cannot_be_verified(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "data"
            data.mkdir()
            self._write_dev_installation(data)
            dev = root / "dev"
            dev.mkdir()
            layout = {
                "root": root,
                "dev_root": dev,
                "environment": root / "application" / "environment",
                "data_root": data,
            }
            with (
                patch.object(
                    updater,
                    "resolve_source",
                    return_value=("main", "a" * 40, "aaaaaaaaaaaa"),
                ),
                patch.object(updater, "_local_git_commit", return_value="b" * 40),
                patch.object(
                    updater,
                    "create_backup",
                    side_effect=updater.UpdateError("backup verification failed"),
                ),
                patch.object(updater, "_request_json") as request_json,
            ):
                with self.assertRaisesRegex(
                    updater.UpdateError, "backup verification failed"
                ):
                    updater.perform_update(layout, development=True)

            request_json.assert_not_called()

    def test_main_update_state_preserves_last_official_release(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            data = Path(temporary)
            updater._write_update_state(
                data, channel="release", version="v_0.02", commit="d" * 40
            )
            updater._write_update_state(
                data, channel="main", version="e" * 12, commit="e" * 40
            )
            state = updater._read_update_state(data)
            self.assertEqual(state["last_release_tag"], "v_0.02")
            self.assertEqual(state["installed_channel"], "main")
            self.assertEqual(state["installed_version"], "e" * 12)

    def test_status_shows_release_block_only_when_new_release_exists(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifests = root / "application" / "environment" / "manifests"
            manifests.mkdir(parents=True)
            (manifests / "update_manifest.json").write_text(
                json.dumps({"release_version": "v1.0.0"}), encoding="utf-8"
            )
            layout = {
                "root": root,
                "environment": root / "application" / "environment",
                "data_root": root / "data",
            }
            output = __import__("io").StringIO()
            with (
                patch.object(
                    updater,
                    "_request_json",
                    return_value={"tag_name": "v1.1.0"},
                ) as request,
                patch.object(
                    updater, "_experience", return_value=__import__("cli_experience")
                ),
                patch("sys.stdout", output),
            ):
                updater.report_available_release(layout)
            request.assert_called_once()
            message = output.getvalue()
            self.assertIn("^  NEW QUANTVEX RELEASE AVAILABLE", message)
            self.assertIn("Installed Version: v1.0.0", message)
            self.assertIn("Latest Version:    v1.1.0", message)
            self.assertIn("A new QuantVex release is available.", message)
            self.assertIn(
                "To update, run 'quantvex update' whenever you wish.", message
            )
            self.assertNotIn("Update Status", message)

    def test_status_hides_release_block_when_already_current(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifests = root / "application" / "environment" / "manifests"
            manifests.mkdir(parents=True)
            (manifests / "update_manifest.json").write_text(
                json.dumps({"release_version": "v1.1.0"}), encoding="utf-8"
            )
            layout = {
                "root": root,
                "environment": root / "application" / "environment",
                "data_root": root / "data",
            }
            with patch.object(
                updater, "_request_json", return_value={"tag_name": "v1.1.0"}
            ):
                with patch.object(updater._experience(), "section") as section:
                    updater.report_available_release(layout)
            section.assert_not_called()

    def test_status_silently_skips_release_check_when_network_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifests = root / "application" / "environment" / "manifests"
            manifests.mkdir(parents=True)
            (manifests / "update_manifest.json").write_text(
                json.dumps({"release_version": "v1.0.0"}), encoding="utf-8"
            )
            layout = {
                "root": root,
                "environment": root / "application" / "environment",
                "data_root": root / "data",
            }
            with patch.object(
                updater, "_request_json", side_effect=updater.UpdateError("offline")
            ):
                with patch.object(updater._experience(), "section") as section:
                    updater.report_available_release(layout)
            section.assert_not_called()

    def test_main_update_requires_dev_before_contacting_github(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            layout = {
                "root": root,
                "dev_root": root / "dev",
                "environment": root / "application" / "environment",
                "data_root": root / "data",
            }
            with patch.object(updater, "resolve_source") as resolve:
                with self.assertRaisesRegex(
                    updater.UpdateError, "only for developer installations"
                ):
                    updater.perform_update(layout, development=True)
            resolve.assert_not_called()


if __name__ == "__main__":
    unittest.main()
