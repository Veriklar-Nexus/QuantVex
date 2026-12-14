"""Tests for OS adapters and WSL-aware execution context."""
from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path

from core.control_center.platform.context import detect_platform_context
from core.control_center.platform import get_platform_adapter


class PlatformContextTests(unittest.TestCase):
    def test_native_windows_context(self) -> None:
        context = detect_platform_context(system="Windows", machine="AMD64", environ={})
        self.assertEqual(context.execution_os, "windows")
        self.assertEqual(context.architecture, "x86_64")
        self.assertFalse(context.is_wsl)
        self.assertIsNone(context.host_os)

    def test_native_linux_context(self) -> None:
        context = detect_platform_context(
            system="Linux", machine="x86_64", environ={},
            proc_version="Linux version 6.8.0-generic", release="6.8.0-generic",
        )
        self.assertEqual(context.execution_os, "linux")
        self.assertFalse(context.is_wsl)
        self.assertIsNone(context.host_os)

    def test_wsl2_is_linux_execution_with_windows_host(self) -> None:
        context = detect_platform_context(
            system="Linux", machine="x86_64",
            environ={"WSL_INTEROP": "/run/WSL/123_interop", "WSL_DISTRO_NAME": "Ubuntu"},
            proc_version="Linux version 6.6.87.2-microsoft-standard-WSL2",
            release="6.6.87.2-microsoft-standard-WSL2",
        )
        self.assertEqual(context.execution_os, "linux")
        self.assertTrue(context.is_wsl)
        self.assertEqual(context.host_os, "windows")
        self.assertEqual(context.wsl_version, 2)
        self.assertEqual(context.platform_key, "linux-x86_64")

    def test_wsl1_detected_without_interop(self) -> None:
        context = detect_platform_context(
            system="Linux", machine="aarch64", environ={},
            proc_version="Linux version 4.4.0-Microsoft",
            release="4.4.0-Microsoft",
        )
        self.assertTrue(context.is_wsl)
        self.assertEqual(context.wsl_version, 1)
        self.assertEqual(context.architecture, "arm64")

    def test_wsl_environment_marker_is_sufficient(self) -> None:
        context = detect_platform_context(
            system="Linux", machine="x86_64",
            environ={"WSL_DISTRO_NAME": "Ubuntu"},
            proc_version="", release="generic",
        )
        self.assertTrue(context.is_wsl)
        self.assertEqual(context.host_os, "windows")

    def test_unknown_platform_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unsupported operating system"):
            detect_platform_context(system="Plan9", machine="x86_64", environ={})


class PlatformAdapterTests(unittest.TestCase):
    def test_factory_selects_adapter_for_execution_os(self) -> None:
        windows = detect_platform_context(system="Windows", machine="AMD64", environ={})
        linux = detect_platform_context(
            system="Linux", machine="x86_64", environ={"WSL_INTEROP": "present"},
            proc_version="", release="generic",
        )
        macos = detect_platform_context(system="Darwin", machine="arm64", environ={})
        self.assertEqual(type(get_platform_adapter(windows)).__name__, "WindowsAdapter")
        self.assertEqual(type(get_platform_adapter(linux)).__name__, "LinuxAdapter")
        self.assertEqual(type(get_platform_adapter(macos)).__name__, "MacOSAdapter")

    def test_adapter_runs_child_with_utf8_output(self) -> None:
        context = detect_platform_context(
            system="Linux", machine="x86_64", environ={},
            proc_version="Linux", release="generic",
        )
        with tempfile.TemporaryDirectory() as directory:
            result = get_platform_adapter(context).run(
                [os.sys.executable, "-c", "print('QuantVex ✓')"],
                cwd=Path(directory),
                env={},
                timeout=5,
            )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "QuantVex ✓")

    def test_windows_executable_name(self) -> None:
        context = detect_platform_context(system="Windows", machine="AMD64", environ={})
        adapter = get_platform_adapter(context)
        self.assertEqual(adapter.executable_path(Path("runtime"), "python"), Path("runtime/python.exe"))
        self.assertEqual(adapter.executable_path(Path("runtime"), "uv.exe"), Path("runtime/uv.exe"))

    def test_linux_adapter_sets_user_execute_bit_only(self) -> None:
        context = detect_platform_context(
            system="Linux", machine="x86_64", environ={},
            proc_version="Linux", release="generic",
        )
        adapter = get_platform_adapter(context)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "tool"
            target.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            target.chmod(stat.S_IRUSR | stat.S_IWUSR)
            adapter.prepare_executable(target)
            mode = stat.S_IMODE(target.stat().st_mode)
            self.assertTrue(mode & stat.S_IXUSR)
            self.assertFalse(mode & stat.S_IXGRP)
            self.assertFalse(mode & stat.S_IXOTH)

    def test_linux_adapter_does_not_override_explicit_locale(self) -> None:
        context = detect_platform_context(
            system="Linux", machine="x86_64", environ={},
            proc_version="Linux", release="generic",
        )
        env = get_platform_adapter(context).build_environment(
            {"LANG": "en_US.UTF-8", "LC_CTYPE": "en_US.UTF-8"}
        )
        self.assertEqual(env["LANG"], "en_US.UTF-8")
        self.assertEqual(env["LC_CTYPE"], "en_US.UTF-8")
        self.assertEqual(env["PYTHONIOENCODING"], "utf-8")


if __name__ == "__main__":
    unittest.main()
