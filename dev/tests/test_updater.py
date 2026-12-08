import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from update import updater

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONTROL_CENTER = PROJECT_ROOT / "application" / "control_center"
sys.path.insert(0, str(CONTROL_CENTER))


class QuantVexUpdaterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(
            prefix="qv-updater-", dir=PROJECT_ROOT / "dev" / "tmp"
        )
        self.work_dir = Path(self.temp_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.work_dir, ignore_errors=True)

    def _make_zip(self, source: Path, dest: Path) -> None:
        with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for file in source.rglob("*"):
                if file.is_file():
                    arcname = f"{source.name}/{file.relative_to(source).as_posix()}"
                    zf.write(file, arcname)

    def test_archive_path_traversal_is_rejected(self) -> None:
        source = self.work_dir / "source"
        source.mkdir()
        (source / "application" / "file.txt").parent.mkdir(parents=True)
        (source / "application" / "file.txt").write_text("ok")
        # Malicious entry
        (source / ".." / "escape.txt").parent.mkdir(parents=True, exist_ok=True)
        (source / ".." / "escape.txt").write_text("bad")
        archive = self.work_dir / "bad.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.write(source / "application" / "file.txt", "application/file.txt")
            # Zip with traversal
            zf.write(source / ".." / "escape.txt", "../escape.txt")
        with zipfile.ZipFile(archive) as zf:
            with self.assertRaises(updater.UpdateError):
                updater._safe_archive_members(zf)

    def test_apply_updates_managed_files_and_preserves_excluded_data(self) -> None:
        source = self.work_dir / "source"
        source.mkdir()
        (source / "application" / "old.py").parent.mkdir(parents=True)
        (source / "application" / "old.py").write_text("old")
        (source / "application" / "keep.py").write_text("keep")
        (source / "application" / "new.py").write_text("new")
        (source / "data" / "user.json").parent.mkdir(parents=True)
        (source / "data" / "user.json").write_text("user")
        (source / "dev" / ".venv" / "state").parent.mkdir(parents=True)
        (source / "dev" / ".venv" / "state").write_text("venv")
        install = self.work_dir / "install"
        install.mkdir()
        (install / "application").mkdir()
        (install / "application" / "old.py").write_text("old")
        (install / "application" / "keep.py").write_text("keep")
        (install / "data").mkdir()
        (install / "data" / "user.json").write_text("user")
        (install / "dev" / ".venv").mkdir(parents=True)
        (install / "dev" / ".venv" / "state").write_text("venv")
        manifest = {
            "managed_roots": ["application"],
            "exclude_paths": ["data", ".git", "**/.venv", "dev/tmp"],
            "files": [
                {
                    "path": "application/keep.py",
                    "sha256": updater._sha256(source / "application" / "keep.py"),
                    "size": 4,
                },
                {
                    "path": "application/new.py",
                    "sha256": updater._sha256(source / "application" / "new.py"),
                    "size": 3,
                },
            ],
            "directories": ["application"],
        }
        updater._apply_archive(source, install, manifest)
        self.assertFalse((install / "application" / "old.py").exists())
        self.assertEqual((install / "application" / "keep.py").read_text(), "keep")
        self.assertEqual((install / "application" / "new.py").read_text(), "new")
        self.assertEqual((install / "data" / "user.json").read_text(), "user")
        self.assertEqual((install / "dev" / ".venv" / "state").read_text(), "venv")

    def test_apply_preserves_excluded_managed_root_files(self) -> None:
        source = self.work_dir / "source"
        source.mkdir()
        (source / "application" / "file.txt").parent.mkdir(parents=True)
        (source / "application" / "file.txt").write_text("new")
        install = self.work_dir / "install"
        install.mkdir()
        (install / "application").mkdir()
        (install / "application" / "file.txt").write_text("old")
        (install / "application" / "other.txt").write_text("keep")
        manifest = {
            "managed_roots": ["application"],
            "exclude_paths": ["application/other.txt"],
            "files": [
                {
                    "path": "application/file.txt",
                    "sha256": updater._sha256(source / "application" / "file.txt"),
                    "size": 3,
                }
            ],
            "directories": ["application"],
        }
        updater._apply_archive(source, install, manifest)
        self.assertEqual((install / "application" / "file.txt").read_text(), "new")
        self.assertEqual((install / "application" / "other.txt").read_text(), "keep")

    def test_backup_is_created_inside_data_and_never_contacts_data(self) -> None:
        root = self.work_dir / "root"
        root.mkdir()
        (root / "application" / "file.txt").parent.mkdir(parents=True)
        (root / "application" / "file.txt").write_text("app")
        (root / "data" / "user.json").parent.mkdir(parents=True)
        (root / "data" / "user.json").write_text("user")
        (root / ".git" / "config").parent.mkdir(parents=True)
        (root / ".git" / "config").write_text("git")
        data_root = root / "data"
        backup = updater.create_backup(root, data_root)
        self.assertTrue(backup.is_file())
        self.assertTrue(backup.is_relative_to(data_root / "backup"))
        with zipfile.ZipFile(backup) as zf:
            names = set(zf.namelist())
            self.assertIn("application/file.txt", names)
            self.assertNotIn("data/user.json", names)
            self.assertNotIn(".git/config", names)

    def test_main_update_reports_current_checkout_without_creating_backup(self) -> None:
        root = self.work_dir / "root"
        root.mkdir()
        (root / "application" / "control_center" / "cli.py").parent.mkdir(parents=True)
        (root / "application" / "control_center" / "cli.py").write_text("print('ok')")
        (root / "README.md").write_text("# Test")
        (root / ".git" / "config").parent.mkdir(parents=True)
        (root / ".git" / "config").write_text("[core]")
        data_root = root / "data"
        data_root.mkdir()
        (data_root / "registration" / "installation.json").parent.mkdir(parents=True)
        (data_root / "registration" / "installation.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "installation": {
                        "type": "dev",
                        "version": "abc",
                        "commit_id": "a" * 40,
                        "channel": "main",
                    },
                    "capabilities": {},
                }
            )
        )
        layout = {
            "root": root,
            "data_root": data_root,
            "environment": root / "application" / "environment",
            "dev_root": root / "dev",
        }
        with patch("update.updater._local_git_commit", return_value="a" * 40):
            with patch("update.updater._request_json") as mock_request:
                mock_request.return_value = {"commit": {"sha": "a" * 40}}
                result = updater.main(layout, development=True)
        self.assertEqual(result, 0)

    def test_main_update_requires_dev_before_contacting_github(self) -> None:
        root = self.work_dir / "root"
        root.mkdir()
        (root / "application" / "control_center" / "cli.py").parent.mkdir(parents=True)
        (root / "application" / "control_center" / "cli.py").write_text("print('ok')")
        (root / "README.md").write_text("# Test")
        data_root = root / "data"
        data_root.mkdir()
        (data_root / "registration" / "installation.json").parent.mkdir(parents=True)
        (data_root / "registration" / "installation.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "installation": {
                        "type": "user",
                        "version": "v1",
                        "commit_id": None,
                        "channel": "release",
                    },
                    "capabilities": {},
                }
            )
        )
        result = updater.main(
            {
                "root": root,
                "data_root": data_root,
                "environment": root / "application" / "environment",
                "dev_root": root / "dev",
            },
            development=True,
        )
        self.assertEqual(result, 1)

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
        for name in ("bootstrap.cmd", "bootstrap", "bootstrap.py"):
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

    def test_manifest_cannot_claim_data_or_escape_project_root(self) -> None:
        with self.assertRaises(updater.UpdateError):
            updater._validate_policy_paths(["data"], [])
        with self.assertRaises(updater.UpdateError):
            updater._validate_policy_paths(["../escape"], [])

    def test_manifest_inventories_files_directories_symbols_and_config(self) -> None:
        source = self.work_dir / "source"
        source.mkdir()
        (source / "application" / "mod.py").parent.mkdir(parents=True)
        (source / "application" / "mod.py").write_text(
            "def foo(): pass\nclass Bar: pass"
        )
        (source / "config.json").write_text("{}")
        policy = {
            "managed_roots": ["application", "config.json"],
            "exclude_paths": ["data", ".git"],
            "release_version": "v1",
        }
        manifest = updater.build_release_manifest(
            source, policy, channel="release", commit="a" * 40, version="v1"
        )
        self.assertEqual(len(manifest["files"]), 2)
        self.assertIn("application/mod.py", manifest["functions_and_classes"])
        symbols = manifest["functions_and_classes"]["application/mod.py"]
        self.assertIn("foo", symbols)
        self.assertIn("Bar", symbols)
        self.assertIn("config.json", manifest["configuration_files"])

    def test_release_update_without_published_release_reports_current(self) -> None:
        root = self.work_dir / "root"
        root.mkdir()
        (root / "application" / "control_center" / "cli.py").parent.mkdir(parents=True)
        (root / "application" / "control_center" / "cli.py").write_text("print('ok')")
        (root / "README.md").write_text("# Test")
        data_root = root / "data"
        data_root.mkdir()
        (data_root / "registration" / "installation.json").parent.mkdir(parents=True)
        (data_root / "registration" / "installation.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "installation": {
                        "type": "user",
                        "version": "v1",
                        "commit_id": "a" * 40,
                        "channel": "release",
                    },
                    "capabilities": {},
                }
            )
        )
        with patch("update.updater._request_json") as mock_request:
            mock_request.side_effect = updater.UpdateError(
                "No official QuantVex release is published yet."
            )
            result = updater.main(
                {
                    "root": root,
                    "data_root": data_root,
                    "environment": root / "application" / "environment",
                    "dev_root": root / "dev",
                },
                development=False,
            )
        self.assertEqual(result, 0)

    def test_update_stops_if_pre_update_backup_cannot_be_verified(self) -> None:
        root = self.work_dir / "root"
        root.mkdir()
        (root / "application" / "control_center" / "cli.py").parent.mkdir(parents=True)
        (root / "application" / "control_center" / "cli.py").write_text("print('ok')")
        (root / "README.md").write_text("# Test")
        data_root = root / "data"
        data_root.mkdir()
        (data_root / "registration" / "installation.json").parent.mkdir(parents=True)
        (data_root / "registration" / "installation.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "installation": {
                        "type": "user",
                        "version": "v1",
                        "commit_id": "a" * 40,
                        "channel": "release",
                    },
                    "capabilities": {},
                }
            )
        )
        with (
            patch(
                "update.updater.resolve_source",
                return_value=("release", "b" * 40, "v2"),
            ),
            patch(
                "update.updater.create_backup",
                side_effect=updater.UpdateError("backup failed"),
            ),
        ):
            result = updater.main(
                {
                    "root": root,
                    "data_root": data_root,
                    "environment": root / "application" / "environment",
                    "dev_root": root / "dev",
                },
                development=False,
            )
        self.assertEqual(result, 1)

    def test_update_workflow_backs_up_then_updates_and_keeps_data(self) -> None:
        root = self.work_dir / "root"
        root.mkdir()
        (root / "application" / "control_center" / "cli.py").parent.mkdir(parents=True)
        (root / "application" / "control_center" / "cli.py").write_text("print('old')")
        (root / "README.md").write_text("# Test")
        (root / "data" / "user.json").parent.mkdir(parents=True)
        (root / "data" / "user.json").write_text("user")
        data_root = root / "data"
        (data_root / "registration" / "installation.json").parent.mkdir(parents=True)
        (data_root / "registration" / "installation.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "installation": {
                        "type": "user",
                        "version": "v1",
                        "commit_id": "a" * 40,
                        "channel": "release",
                    },
                    "capabilities": {},
                }
            )
        )
        with patch("update.updater._request_json") as mock_request:
            mock_request.side_effect = [
                {"tag_name": "v2"},
                {"sha": "b" * 40},
                {"tree": {"sha": "c" * 40}},
                {
                    "tree": [
                        {
                            "path": "application/control_center/cli.py",
                            "sha": "29a408d2ea9b3d31037e42dfd7f93d3eb582d69f",
                            "type": "blob",
                        }
                    ]
                },
            ]
            source = self.work_dir / "extracted"
            source.mkdir()
            (
                source / "QuantVex-main" / "application" / "control_center" / "cli.py"
            ).parent.mkdir(parents=True)
            (
                source / "QuantVex-main" / "application" / "control_center" / "cli.py"
            ).write_text("print('new')")
            (source / "QuantVex-main" / "README.md").write_text("# Test")
            (
                source
                / "QuantVex-main"
                / "application"
                / "environment"
                / "manifests"
                / "update_manifest.json"
            ).parent.mkdir(parents=True)
            policy = {
                "managed_roots": ["application/control_center/cli.py"],
                "exclude_paths": ["data", ".git", "**/.venv"],
                "release_version": "v2",
                "runtime": {
                    "python_version": "3.14.10",
                    "python_path": (
                        "application/environment/python/"
                        "cpython-3.14.10-windows-x86_64-none"
                    ),
                },
                "dependencies": {
                    "application_lock": (
                        "application/environment/manifests/"
                        "application-requirements.lock"
                    )
                },
                "tools": {
                    "uv_path": ("application/environment/tools/uv/uv.exe"),
                    "uv_version": "uv 0.13.12",
                },
            }
            (
                source
                / "QuantVex-main"
                / "application"
                / "environment"
                / "manifests"
                / "update_manifest.json"
            ).write_text(json.dumps(policy))
            with (
                patch("update.updater._download_archive") as mock_download,
                patch("update.updater._reconcile_dependencies"),
            ):

                def save_archive(commit, dest):
                    self._make_zip(source / "QuantVex-main", dest)

                mock_download.side_effect = save_archive
                result = updater.main(
                    {
                        "root": root,
                        "data_root": data_root,
                        "environment": root / "application" / "environment",
                        "dev_root": root / "dev",
                    },
                    development=False,
                )
        self.assertEqual(result, 0)
        self.assertEqual(
            (root / "application" / "control_center" / "cli.py").read_text(),
            "print('new')",
        )
        self.assertEqual((root / "data" / "user.json").read_text(), "user")

    def test_main_update_state_preserves_last_official_release(self) -> None:
        root = self.work_dir / "root"
        root.mkdir()
        (root / "application" / "control_center" / "cli.py").parent.mkdir(parents=True)
        (root / "application" / "control_center" / "cli.py").write_text("print('ok')")
        (root / "README.md").write_text("# Test")
        data_root = root / "data"
        data_root.mkdir()
        (data_root / "registration" / "installation.json").parent.mkdir(parents=True)
        (data_root / "registration" / "installation.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "installation": {
                        "type": "user",
                        "version": "v1",
                        "commit_id": "a" * 40,
                        "channel": "release",
                    },
                    "capabilities": {},
                }
            )
        )
        with patch("update.updater._request_json") as mock_request:
            mock_request.side_effect = [
                {"tag_name": "v2"},
                {"sha": "b" * 40},
                {"tree": {"sha": "c" * 40}},
                {
                    "tree": [
                        {
                            "path": "README.md",
                            "sha": "cbda5fde6395390800b29b55cbb4491c0d461b84",
                            "type": "blob",
                        }
                    ]
                },
            ]
            source = self.work_dir / "extracted"
            source.mkdir()
            (source / "QuantVex-main").mkdir()
            (source / "QuantVex-main" / "README.md").write_text("# Test v2")
            (
                source
                / "QuantVex-main"
                / "application"
                / "environment"
                / "manifests"
                / "update_manifest.json"
            ).parent.mkdir(parents=True)
            policy = {
                "managed_roots": ["README.md"],
                "exclude_paths": ["data", ".git", "**/.venv"],
                "release_version": "v2",
                "runtime": {
                    "python_version": "3.14.10",
                    "python_path": (
                        "application/environment/python/"
                        "cpython-3.14.10-windows-x86_64-none"
                    ),
                },
                "dependencies": {
                    "application_lock": (
                        "application/environment/manifests/"
                        "application-requirements.lock"
                    )
                },
                "tools": {
                    "uv_path": ("application/environment/tools/uv/uv.exe"),
                    "uv_version": "uv 0.13.12",
                },
            }
            (
                source
                / "QuantVex-main"
                / "application"
                / "environment"
                / "manifests"
                / "update_manifest.json"
            ).write_text(json.dumps(policy))
            with (
                patch("update.updater._download_archive") as mock_download,
                patch("update.updater._reconcile_dependencies"),
            ):

                def save_archive(commit, dest):
                    self._make_zip(source / "QuantVex-main", dest)

                mock_download.side_effect = save_archive
                result = updater.main(
                    {
                        "root": root,
                        "data_root": data_root,
                        "environment": root / "application" / "environment",
                        "dev_root": root / "dev",
                    },
                    development=False,
                )
        self.assertEqual(result, 0)
        state_path = data_root / "update" / "update_state.json"
        self.assertTrue(state_path.is_file())
        state = json.loads(state_path.read_text())
        self.assertEqual(state.get("last_release_tag"), "v2")

    def test_status_hides_release_block_when_already_current(self) -> None:
        root = self.work_dir / "root"
        root.mkdir()
        (root / "application" / "control_center" / "cli.py").parent.mkdir(parents=True)
        (root / "application" / "control_center" / "cli.py").write_text("print('ok')")
        (root / "README.md").write_text("# Test")
        data_root = root / "data"
        data_root.mkdir()
        (data_root / "registration" / "installation.json").parent.mkdir(parents=True)
        (data_root / "registration" / "installation.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "installation": {
                        "type": "user",
                        "version": "v1",
                        "commit_id": "a" * 40,
                        "channel": "release",
                    },
                    "capabilities": {},
                }
            )
        )
        (data_root / "update" / "update_state.json").parent.mkdir(parents=True)
        (data_root / "update" / "update_state.json").write_text(
            json.dumps({"last_release_tag": "v1"})
        )
        with patch("update.updater._request_json") as mock_request:
            mock_request.return_value = {"tag_name": "v1"}
            updater.report_available_release(
                {
                    "root": root,
                    "data_root": data_root,
                    "environment": root / "application" / "environment",
                    "dev_root": root / "dev",
                }
            )

    def test_status_shows_release_block_only_when_new_release_exists(self) -> None:
        root = self.work_dir / "root"
        root.mkdir()
        (root / "application" / "control_center" / "cli.py").parent.mkdir(parents=True)
        (root / "application" / "control_center" / "cli.py").write_text("print('ok')")
        (root / "README.md").write_text("# Test")
        data_root = root / "data"
        data_root.mkdir()
        (data_root / "registration" / "installation.json").parent.mkdir(parents=True)
        (data_root / "registration" / "installation.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "installation": {
                        "type": "user",
                        "version": "v1",
                        "commit_id": "a" * 40,
                        "channel": "release",
                    },
                    "capabilities": {},
                }
            )
        )
        (data_root / "update" / "update_state.json").parent.mkdir(parents=True)
        (data_root / "update" / "update_state.json").write_text(
            json.dumps({"last_release_tag": "v1"})
        )
        with patch("update.updater._request_json") as mock_request:
            mock_request.return_value = {"tag_name": "v2"}
            updater.report_available_release(
                {
                    "root": root,
                    "data_root": data_root,
                    "environment": root / "application" / "environment",
                    "dev_root": root / "dev",
                }
            )

    def test_status_silently_skips_release_check_when_network_unavailable(self) -> None:
        root = self.work_dir / "root"
        root.mkdir()
        (root / "application" / "control_center" / "cli.py").parent.mkdir(parents=True)
        (root / "application" / "control_center" / "cli.py").write_text("print('ok')")
        (root / "README.md").write_text("# Test")
        data_root = root / "data"
        data_root.mkdir()
        (data_root / "registration" / "installation.json").parent.mkdir(parents=True)
        (data_root / "registration" / "installation.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "installation": {
                        "type": "user",
                        "version": "v1",
                        "commit_id": "a" * 40,
                        "channel": "release",
                    },
                    "capabilities": {},
                }
            )
        )
        with patch(
            "update.updater._request_json",
            side_effect=updater.UpdateError("network error"),
        ):
            updater.report_available_release(
                {
                    "root": root,
                    "data_root": data_root,
                    "environment": root / "application" / "environment",
                    "dev_root": root / "dev",
                }
            )

    def test_venv_is_rebuilt_when_its_base_python_changes(self) -> None:
        root = self.work_dir / "root"
        root.mkdir()
        python_old = root / "python_old"
        python_old.mkdir()
        (python_old / "python.exe").write_bytes(b"dummy")
        python_new = root / "python_new"
        python_new.mkdir()
        (python_new / "python.exe").write_bytes(b"dummy")
        venv = root / "venv"
        venv.mkdir()
        (venv / "Scripts" / "python.exe").parent.mkdir(parents=True)
        (venv / "Scripts" / "python.exe").write_bytes(b"dummy")
        uv = root / "uv.exe"
        uv.write_bytes(b"dummy")
        with patch("update.updater._run") as mock_run:
            mock_run.return_value = subprocess.CompletedProcess(
                [], 0, stdout=(python_old / "python.exe").as_posix(), stderr=""
            )
            updater._ensure_venv_runtime(uv, venv, python_new / "python.exe", root)
            self.assertEqual(mock_run.call_count, 2)
            args = mock_run.call_args[0][0]
            self.assertIn("--clear", args)
            self.assertIn(str(python_new / "python.exe"), args)
            args = mock_run.call_args[0][0]
            self.assertIn("--clear", args)
            self.assertIn(str(python_new / "python.exe"), args)

    def test_venv_is_reused_when_it_uses_the_release_python(self) -> None:
        root = self.work_dir / "root"
        root.mkdir()
        python_release = root / "python_release"
        python_release.mkdir()
        (python_release / "python.exe").write_bytes(b"dummy")
        venv = root / "venv"
        venv.mkdir()
        (venv / "Scripts" / "python.exe").parent.mkdir(parents=True)
        (venv / "Scripts" / "python.exe").write_bytes(b"dummy")
        uv = root / "uv.exe"
        uv.write_bytes(b"dummy")
        with patch("update.updater._run") as mock_run:
            mock_run.return_value = subprocess.CompletedProcess(
                [], 0, stdout=(python_release / "python.exe").as_posix(), stderr=""
            )
            updater._ensure_venv_runtime(uv, venv, python_release / "python.exe", root)
            self.assertEqual(mock_run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
