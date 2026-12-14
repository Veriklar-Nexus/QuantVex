"""Tests for Python-owned identity setup and schema preservation."""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path

from core.control_center.platform import PlatformContext
from core.control_center.runtime.manager import RuntimePaths
from core.control_center.setup.identity import IdentityPaths, IdentitySetup, IdentitySetupError


class IdentitySetupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "abc"
        (self.root / "core/control_center/core/cli").mkdir(parents=True)
        (self.root / "core/control_center/core/cli/main.py").write_text("# fixture\n", encoding="utf-8")
        manifest = self.root / "essentials/runtime/manifests/bootstrap_manifest.json"
        manifest.parent.mkdir(parents=True)
        manifest.write_text(json.dumps({"schema_version": 1, "python_version": "3.14.10", "uv_version": "0.9.0"}), encoding="utf-8")
        self.context = PlatformContext("linux", "x86_64", False, None, None)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def setup_identity(self, root: Path | None = None, *, context=None, version="6.1-test"):
        return IdentitySetup(root or self.root, context=context or self.context, os_version=version).run()

    def test_project_root_is_resolved_from_quantvex_code_not_folder_name(self) -> None:
        identity_paths = IdentityPaths.from_project_root(self.root)
        runtime_paths = RuntimePaths.from_project_root(self.root)
        self.assertEqual(self.root.name, "abc")
        self.assertEqual(identity_paths.project_root, self.root.resolve())
        self.assertEqual(runtime_paths.project_root, self.root.resolve())
        result = self.setup_identity()
        self.assertEqual(result.project_location, str(self.root.resolve()))

    def test_first_run_creates_both_schema_v1_records(self) -> None:
        result = self.setup_identity()
        registration = json.loads((self.root / "data/registration/registration.json").read_text())
        system = json.loads((self.root / "data/registration/system_info.json").read_text())
        self.assertEqual(result.registration_action, "created")
        self.assertEqual(result.system_info_action, "created")
        self.assertEqual(registration["schema_version"], 1)
        self.assertEqual(registration["project_id"], result.project_id)
        uuid.UUID(result.project_id)
        self.assertEqual(registration["project_location"], str(self.root.resolve()))
        self.assertEqual(system["schema_version"], 1)
        self.assertEqual(system["status"], "success")
        self.assertEqual(system["stage"], "system_detection")
        self.assertEqual(system["data"]["platform"], "linux-x86_64")
        self.assertEqual(system["data"]["os_version"], "6.1-test")

    def test_repeat_setup_reuses_project_id_and_does_not_rewrite_records(self) -> None:
        first = self.setup_identity()
        registration_path = self.root / "data/registration/registration.json"
        system_path = self.root / "data/registration/system_info.json"
        registration_before = registration_path.read_bytes()
        system_before = system_path.read_bytes()
        second = self.setup_identity()
        self.assertEqual(first.project_id, second.project_id)
        self.assertEqual(second.registration_action, "reused")
        self.assertEqual(second.system_info_action, "reused")
        self.assertEqual(registration_path.read_bytes(), registration_before)
        self.assertEqual(system_path.read_bytes(), system_before)

    def test_host_change_updates_system_info_but_preserves_project_id(self) -> None:
        first = self.setup_identity()
        changed_context = PlatformContext("linux", "arm64", True, "windows", 2)
        second = self.setup_identity(context=changed_context, version="6.2-test")
        self.assertEqual(first.project_id, second.project_id)
        self.assertEqual(second.registration_action, "reused")
        self.assertEqual(second.system_info_action, "updated")
        saved = json.loads((self.root / "data/registration/system_info.json").read_text())
        self.assertEqual(saved["data"]["architecture"], "arm64")
        self.assertEqual(saved["data"]["execution_environment"], "wsl")
        self.assertEqual(changed_context.host_os, "windows")

    def test_relocation_generates_new_project_id(self) -> None:
        first = self.setup_identity()
        moved = Path(self.temporary.name) / "myapp"
        shutil.copytree(self.root, moved)
        second = self.setup_identity(moved)
        self.assertNotEqual(first.project_id, second.project_id)
        self.assertEqual(second.registration_action, "updated")
        saved = json.loads((moved / "data/registration/registration.json").read_text())
        self.assertEqual(saved["project_location"], str(moved.resolve()))

    def test_invalid_uuid_is_replaced_without_changing_schema(self) -> None:
        self.setup_identity()
        registration_path = self.root / "data/registration/registration.json"
        registration = json.loads(registration_path.read_text())
        registration["project_id"] = "not-a-uuid"
        registration_path.write_text(json.dumps(registration), encoding="utf-8")
        result = self.setup_identity()
        self.assertNotEqual(result.project_id, "not-a-uuid")
        self.assertEqual(result.registration_action, "updated")
        self.assertEqual(json.loads(registration_path.read_text())["schema_version"], 1)

    def test_windows_location_comparison_is_case_insensitive(self) -> None:
        first = self.setup_identity(context=PlatformContext("windows", "x86_64", False, None, None))
        registration_path = self.root / "data/registration/registration.json"
        registration = json.loads(registration_path.read_text())
        registration["project_location"] = str(self.root.resolve()).swapcase()
        registration_path.write_text(json.dumps(registration), encoding="utf-8")
        second = self.setup_identity(context=PlatformContext("windows", "x86_64", False, None, None))
        self.assertEqual(first.project_id, second.project_id)
        self.assertEqual(second.registration_action, "reused")

    def test_corrupt_registration_is_not_silently_overwritten(self) -> None:
        registration_path = self.root / "data/registration/registration.json"
        registration_path.parent.mkdir(parents=True)
        registration_path.write_text("{broken", encoding="utf-8")
        with self.assertRaises(IdentitySetupError):
            self.setup_identity()
        self.assertEqual(registration_path.read_text(encoding="utf-8"), "{broken")

    def test_corrupt_system_info_is_not_silently_overwritten(self) -> None:
        system_path = self.root / "data/registration/system_info.json"
        system_path.parent.mkdir(parents=True)
        system_path.write_text("[]", encoding="utf-8")
        with self.assertRaises(IdentitySetupError):
            self.setup_identity()
        self.assertEqual(system_path.read_text(encoding="utf-8"), "[]")

    def test_unrelated_user_data_is_untouched(self) -> None:
        user_data = self.root / "data/user-owned/profile.json"
        user_data.parent.mkdir(parents=True)
        user_data.write_text('{"keep":true}', encoding="utf-8")
        self.setup_identity()
        self.assertEqual(user_data.read_text(encoding="utf-8"), '{"keep":true}')


if __name__ == "__main__":
    unittest.main()
