"""Unit tests for the project-local runtime manager foundation."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from core.control_center.runtime.manager import (
    RuntimeDiscoveryError,
    RuntimeLockError,
    RuntimeManager,
    RuntimeErrorBase,
)

ROOT = Path(__file__).resolve().parents[3]


class RuntimeManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manager = RuntimeManager(ROOT)

    def test_manifest_reads_pinned_versions(self) -> None:
        self.assertEqual(self.manager.python_version, "3.14.10")
        self.assertTrue(self.manager.uv_version)

    def test_managed_python_is_project_local_and_pinned(self) -> None:
        probe = self.manager.find_managed_python()
        self.assertTrue(probe.executable.is_relative_to(self.manager.paths.python_root))
        self.assertEqual(probe.version, self.manager.python_version)
        self.assertEqual(probe.machine, self.manager.platform.architecture)

    def test_system_python_is_rejected_as_candidate(self) -> None:
        self.assertIsNone(self.manager.probe_python(Path("/usr/bin/python3")))

    def test_runtime_manager_uses_detected_execution_adapter(self) -> None:
        self.assertEqual(self.manager.context.execution_os, "linux")
        self.assertEqual(type(self.manager.adapter).__name__, "LinuxAdapter")
        self.assertTrue(self.manager.context.is_wsl)
        self.assertEqual(self.manager.context.host_os, "windows")

    def test_managed_python_subprocess_uses_platform_adapter(self) -> None:
        result = self.manager.run_managed(["-I", "-c", "print('QuantVex ✓')"])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "QuantVex ✓")

    def test_control_cli_dispatch_uses_managed_base_python(self) -> None:
        result = self.manager.dispatch_cli(["help"], capture_output=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("Available Commands:", result.stdout)
        self.assertIn("quantvex setup", result.stdout)

    def test_control_cli_dispatch_preserves_command_exit_code(self) -> None:
        result = self.manager.dispatch_cli(["not-a-real-command"], capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("couldn't recognize that command", result.stderr)

    def test_runtime_state_write_is_atomic_and_project_scoped(self) -> None:
        target = self.manager.paths.temp_root / "runtime-manager-test.json"
        try:
            self.manager.write_json_atomic(target, {"status": "ok", "unicode": "✓"})
            self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["status"], "ok")
            self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["unicode"], "✓")
            self.assertEqual(list(target.parent.glob(f".{target.name}.*.tmp")), [])
        finally:
            target.unlink(missing_ok=True)

    def test_runtime_state_write_rejects_external_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RuntimeErrorBase):
                self.manager.write_json_atomic(Path(directory) / "outside.json", {"x": 1})

    def test_runtime_lock_is_exclusive_and_released(self) -> None:
        lock_path = self.manager.paths.temp_root / "runtime-manager-test.lock"
        from core.control_center.runtime.manager import RuntimeOperationLock

        first = RuntimeOperationLock(lock_path, stale_after=60)
        second = RuntimeOperationLock(lock_path, stale_after=60)
        try:
            with first:
                with self.assertRaises(RuntimeLockError):
                    second.__enter__()
                self.assertTrue(lock_path.is_file())
            self.assertFalse(lock_path.exists())
        finally:
            lock_path.unlink(missing_ok=True)

    def test_recent_incomplete_lock_is_not_stolen(self) -> None:
        lock_path = self.manager.paths.temp_root / "runtime-manager-incomplete.lock"
        from core.control_center.runtime.manager import RuntimeOperationLock

        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path.write_text("", encoding="utf-8")
        try:
            with self.assertRaises(RuntimeLockError):
                RuntimeOperationLock(lock_path, stale_after=60).__enter__()
            self.assertTrue(lock_path.exists())
        finally:
            lock_path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
