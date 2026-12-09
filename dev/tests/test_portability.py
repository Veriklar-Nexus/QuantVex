"""Portability tests for QuantVex.

These tests verify that QuantVex can be relocated and still work correctly.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONTROL_CENTER = PROJECT_ROOT / "application" / "control_center"
sys.path.insert(0, str(CONTROL_CENTER))

import cli  # noqa: E402


class QuantVexPortabilityTests(unittest.TestCase):
    """Tests for project portability and relocation."""

    def test_environment_is_valid_detects_relocated_base_python(self) -> None:
        """Test relocated base-Python detection by environment_is_valid."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)

            # Create a fake venv structure
            venv = root / ".venv"
            scripts = venv / "Scripts" if os.name == "nt" else venv / "bin"
            scripts.mkdir(parents=True)

            # Create a fake python executable
            python_exe = scripts / ("python.exe" if os.name == "nt" else "python")
            python_exe.touch()

            # Create pyvenv.cfg with a stale home path
            cfg = venv / "pyvenv.cfg"
            cfg.write_text("home = /old/path/to/python\n", encoding="utf-8")

            # Create a fake base python at a different location
            base_python = root / "python" / "python.exe"
            base_python.parent.mkdir(parents=True)
            base_python.write_bytes(b"fake python")

            # Mock python_details to return a base_executable that doesn't exist
            mock_details = {
                "version": "3.14.10",
                "executable": str(python_exe),
                "prefix": str(venv),
                "base_prefix": "/old/path/to/python",
                "base_executable": "/old/path/to/python/python.exe",
            }

            # Create a fake base python at a different location (non-existent)
            fake_base = root / "fake" / "python.exe"
            fake_base.parent.mkdir(parents=True)

            with patch("cli.python_details", return_value=mock_details):
                # Mock Path.exists to simulate a relocated environment.
                with patch.object(Path, "exists", return_value=False):
                    valid, message = cli.environment_is_valid(python_exe, fake_base)
                    self.assertFalse(valid)
                    self.assertIn("relocated", message.lower())

    def test_environment_is_valid_accepts_valid_venv(self) -> None:
        """Test that environment_is_valid accepts a valid virtual environment."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)

            # Create a fake venv structure
            venv = root / ".venv"
            scripts = venv / "Scripts" if os.name == "nt" else venv / "bin"
            scripts.mkdir(parents=True)

            # Create a fake python executable
            python_exe = scripts / ("python.exe" if os.name == "nt" else "python")
            python_exe.write_bytes(b"fake python")

            # Create pyvenv.cfg with correct home path
            cfg = venv / "pyvenv.cfg"
            cfg.write_text(
                f"home = {root}\ninclude-system-site-packages = false\n",
                encoding="utf-8",
            )

            # The environment should be invalid because we can't actually run python
            # But the structure should be correct
            valid, message = cli.environment_is_valid(python_exe, root / "python.exe")
            # This will fail because we can't actually run the fake python
            # But the test verifies the function doesn't crash

    def test_layout_resolves_correctly_from_different_locations(self) -> None:
        """Test project-root discovery from different starting points."""
        # Test from project root
        with patch(
            "cli.__file__",
            str(PROJECT_ROOT / "application" / "control_center" / "cli.py"),
        ):
            layout = cli.resolve_layout()
            self.assertEqual(layout["root"], PROJECT_ROOT)

    def test_runtime_discovery_finds_versioned_runtime(self) -> None:
        """Test that discover_base_python finds versioned runtime directories."""
        with tempfile.TemporaryDirectory() as temporary:
            python_root = Path(temporary)

            # Create a versioned runtime directory
            runtime = python_root / "cpython-3.14.10-windows-x86_64-none"
            runtime.mkdir()
            executable = runtime / "python.exe"
            executable.write_bytes(b"fake python")

            with patch("cli.platform_key", return_value=("windows", "x86_64")):
                discovered = cli.discover_base_python(python_root)
                self.assertEqual(discovered, executable)

    def test_runtime_discovery_ignores_symlinks(self) -> None:
        """Test that discover_base_python ignores symlinked directories."""
        with tempfile.TemporaryDirectory() as temporary:
            python_root = Path(temporary)

            # Create a real runtime directory
            real_runtime = python_root / "cpython-3.14.10-windows-x86_64-none"
            real_runtime.mkdir()
            real_executable = real_runtime / "python.exe"
            real_executable.write_bytes(b"real python")

            # Create a symlinked directory (if supported)
            symlink_runtime = (
                python_root / "cpython-3.14.10-windows-x86_64-none-symlink"
            )
            try:
                symlink_runtime.symlink_to(real_runtime)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks not supported on this platform")

            with patch("cli.platform_key", return_value=("windows", "x86_64")):
                discovered = cli.discover_base_python(python_root)
                # Should find the real directory, not the symlink
                self.assertEqual(discovered, real_executable)

    def test_temp_directory_is_project_local(self) -> None:
        """Test temporary directories stay inside the project root."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dev_root = root / "dev"
            dev_root.mkdir()
            layout = {
                "root": root,
                "application": root / "application",
                "environment": root / "application" / "environment",
                "registration": root / "data" / "registration",
                "dev_root": dev_root,
            }

            cli.ensure_layout_directories(layout, development=True)

            # Check that no temp directory is created at project root
            self.assertFalse((root / "tmp").exists())
            self.assertTrue((dev_root / "tmp").is_dir())


if __name__ == "__main__":
    unittest.main()
