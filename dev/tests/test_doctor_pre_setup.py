"""Tests for Doctor behavior before installation initialization."""

from __future__ import annotations

import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

CONTROL_CENTER = Path(__file__).resolve().parents[2] / "application" / "control_center"
sys.path.insert(0, str(CONTROL_CENTER))

from diagnostics.doctor import run_doctor  # noqa: E402


class PreSetupDoctorTests(TestCase):
    def make_layout(self, root: Path) -> dict[str, Path]:
        dev_root = root / "dev"
        dev_root.mkdir()
        (dev_root / "requirements-dev.lock").touch()
        uv = root / "uv.exe"
        uv.touch()
        return {
            "root": root,
            "dev_root": dev_root,
            "python_root": root / "python",
            "uv": uv,
        }

    def test_no_setup_blockers_returns_standard_not_ready_response(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            layout = self.make_layout(root)
            output = StringIO()
            with (
                patch("cli.discover_base_python", return_value=root / "python.exe"),
                patch(
                    "cli.inspect",
                    side_effect=AssertionError(
                        "pre-setup Doctor must not run full diagnostics"
                    ),
                ),
                redirect_stdout(output),
                redirect_stderr(output),
            ):
                result = run_doctor(layout)

            self.assertEqual(result, 1)
            message = output.getvalue()
            self.assertIn("! QuantVex environment is not ready.", message)
            self.assertIn(
                "What you can do: Please run 'quantvex setup' to prepare the "
                "required environment, then try again.",
                message,
            )
            self.assertNotIn("Installation profile", message)
            self.assertNotIn("DEV", message)
            self.assertNotIn("QuantVex Doctor", message)
            self.assertEqual(
                message.strip(),
                "! QuantVex environment is not ready.\n"
                "  What you can do: Please run 'quantvex setup' to prepare the "
                "required environment, then try again.",
            )

    def test_setup_blockers_are_reported_without_profile_or_general_diagnostics(
        self,
    ) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            layout = self.make_layout(root)
            layout["uv"].unlink()
            output = StringIO()
            with (
                patch("cli.discover_base_python", return_value=None),
                patch(
                    "cli.inspect",
                    side_effect=AssertionError(
                        "pre-setup Doctor must not run full diagnostics"
                    ),
                ),
                redirect_stdout(output),
                redirect_stderr(output),
            ):
                result = run_doctor(layout)

            self.assertEqual(result, 1)
            message = output.getvalue()
            self.assertIn("QuantVex Doctor", message)
            self.assertIn("Bundled Python runtime is missing.", message)
            self.assertIn("Required setup tool 'uv' is missing.", message)
            self.assertIn("run 'quantvex setup'", message)
            self.assertNotIn("Installation profile", message)
            self.assertNotIn("environment is not ready", message.lower())

    def test_developer_lock_file_is_a_setup_prerequisite(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            layout = self.make_layout(root)
            (layout["dev_root"] / "requirements-dev.lock").unlink()
            output = StringIO()
            with (
                patch("cli.discover_base_python", return_value=root / "python.exe"),
                redirect_stdout(output),
                redirect_stderr(output),
            ):
                result = run_doctor(layout)

            self.assertEqual(result, 1)
            self.assertIn("'dev/requirements-dev.lock' is missing", output.getvalue())
