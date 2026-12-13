"""Tests for shared QuantVex host-platform and runtime path detection."""
from __future__ import annotations

import unittest

from core.control_center.platform_utils import get_platform_info


class PlatformInfoTests(unittest.TestCase):
    def test_windows_amd64_uses_windows_runtime_names(self):
        info = get_platform_info(system="Windows", machine="AMD64")

        self.assertEqual(info.system, "windows")
        self.assertEqual(info.architecture, "x86_64")
        self.assertEqual(info.platform_key, "windows-x86_64")
        self.assertEqual(info.scripts_directory, "Scripts")
        self.assertEqual(info.python_executable, "python.exe")
        self.assertEqual(info.uv_executable, "uv.exe")

    def test_linux_aarch64_uses_posix_runtime_names(self):
        info = get_platform_info(system="Linux", machine="aarch64")

        self.assertEqual(info.system, "linux")
        self.assertEqual(info.architecture, "arm64")
        self.assertEqual(info.platform_key, "linux-arm64")
        self.assertEqual(info.scripts_directory, "bin")
        self.assertEqual(info.python_executable, "python")
        self.assertEqual(info.uv_executable, "uv")

    def test_macos_x64_is_normalized(self):
        info = get_platform_info(system="Darwin", machine="x64")

        self.assertEqual(info.platform_key, "macos-x86_64")
        self.assertEqual(info.scripts_directory, "bin")

    def test_rejects_unknown_operating_system(self):
        with self.assertRaisesRegex(ValueError, "Unsupported operating system"):
            get_platform_info(system="Plan9", machine="x86_64")

    def test_rejects_missing_architecture(self):
        with self.assertRaisesRegex(ValueError, "architecture"):
            get_platform_info(system="Linux", machine="")


if __name__ == "__main__":
    unittest.main()
