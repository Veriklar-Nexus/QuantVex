"""Offline tests for the interactive Update CLI."""
from __future__ import annotations

import importlib
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

cli = importlib.import_module("application.control_center.core.cli.main")


class UpdateCLITests(unittest.TestCase):
    def run_update(self, args: list[str], *, choice: str | None = None) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            if choice is None:
                code = cli.handle_update(args)
            else:
                with patch("builtins.input", side_effect=lambda prompt="": (output.write(prompt), choice)[1]):
                    code = cli.handle_update(args)
        return code, output.getvalue()

    def test_bare_update_prompts_then_runs_stable_check(self):
        with patch.object(cli, "_check_stable_updates", return_value=0) as check:
            code, output = self.run_update([], choice="1")
        self.assertEqual(code, 0)
        self.assertIn("Choose an update channel:", output)
        self.assertIn("  1. Release  - Official published releases", output)
        self.assertIn("  2. Main     - Latest commit (Recommended for developers only)", output)
        self.assertIn("  Press Esc to Exit", output)
        self.assertIn("Select channel [1/2]:", output)
        self.assertNotIn("--stable", output)
        check.assert_called_once_with()

    def test_bare_update_escape_cancels_without_changes(self):
        code, output = self.run_update([], choice="\x1b")
        self.assertEqual(code, 0)
        self.assertIn("Update cancelled.", output)

    def test_main_selection_requires_developer_directory(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(cli, "ROOT", Path(temp)):
            code, output = self.run_update([], choice="2")
        self.assertEqual(code, 2)
        self.assertIn("dev/ directory required", output)

    def test_main_selection_dispatches_to_main_checker(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "dev").mkdir()
            with patch.object(cli, "ROOT", root), patch.object(
                cli, "_check_main_updates", return_value=0
            ) as check:
                code, output = self.run_update([], choice="2")
        self.assertEqual(code, 0)
        self.assertIn("Choose an update channel:", output)
        check.assert_called_once_with()

    def test_main_current_output_is_concise(self):
        result = SimpleNamespace(status="current")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "dev").mkdir()
            with patch.object(cli, "ROOT", root), patch(
                "application.control_center.update.orchestrator.check_for_main_updates",
                return_value=SimpleNamespace(main=result),
            ):
                output = io.StringIO()
                with redirect_stdout(output):
                    code = cli._check_main_updates()
        self.assertEqual(code, 0)
        self.assertEqual(output.getvalue().strip(), "Great! Your QuantVex is up to date.")

    def test_main_available_prompts_and_confirms_intent_only(self):
        result = SimpleNamespace(status="available")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "dev").mkdir()
            with patch.object(cli, "ROOT", root), patch(
                "application.control_center.update.orchestrator.check_for_main_updates",
                return_value=SimpleNamespace(main=result),
            ), patch.object(cli, "_read_update_selection_key", side_effect=["\r", "1"]), patch(
                "application.control_center.update.orchestrator.run_main_update",
                return_value=SimpleNamespace(
                    installed=SimpleNamespace(commit="b" * 40, installed_files=12, preserved_local_files=("local.py",)),
                    verification=SimpleNamespace(python_version="3.14.10", uv_version="0.13.12"),
                ),
            ):
                output = io.StringIO()
                with redirect_stdout(output):
                    code = cli._check_main_updates()
        self.assertEqual(code, 0)
        self.assertIn("New QuantVex update available!", output.getvalue())
        self.assertIn("Press 1 to confirm update or Esc to exit.", output.getvalue())
        self.assertIn("Choose option:", output.getvalue())
        self.assertIn("Downloading and verifying the selected Main commit...", output.getvalue())
        self.assertIn("QuantVex Main update completed!", output.getvalue())
        self.assertIn("Files updated: 12", output.getvalue())
        self.assertIn("Local changes preserved: 1", output.getvalue())
        self.assertIn("Environment verification: passed", output.getvalue())
        self.assertIn("backup and automatic rollback are not enabled yet", output.getvalue())

    def test_main_available_escape_exits_without_confirmation(self):
        result = SimpleNamespace(status="available")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "dev").mkdir()
            with patch.object(cli, "ROOT", root), patch(
                "application.control_center.update.orchestrator.check_for_main_updates",
                return_value=SimpleNamespace(main=result),
            ), patch.object(cli, "_read_update_selection_key", return_value="\x1b"):
                output = io.StringIO()
                with redirect_stdout(output):
                    code = cli._check_main_updates()
        self.assertEqual(code, 0)
        self.assertNotIn("Update request confirmed.", output.getvalue())

    def test_channel_flags_and_check_flag_are_not_supported(self):
        for args in (["--stable"], ["--main"], ["--check"], ["--check", "main"]):
            with self.subTest(args=args):
                code, output = self.run_update(args)
                self.assertEqual(code, 2)
                self.assertIn("Usage: quantvex update", output)
                self.assertNotIn("Choose an update channel:", output)

    def test_selection_menu_is_cleared_when_stdout_is_a_terminal(self):
        class TerminalBuffer(io.StringIO):
            def isatty(self):
                return True

        terminal = TerminalBuffer()
        with patch.object(cli.sys, "stdout", terminal):
            cli._clear_update_selection()
        self.assertEqual(terminal.getvalue(), "\r\x1b[4A\x1b[J")

    def test_enter_has_no_effect_and_keeps_menu_open(self):
        with patch.object(cli, "_read_update_selection_key", side_effect=["\r", "2"]):
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                (root / "dev").mkdir()
                with patch.object(cli, "ROOT", root), patch.object(
                    cli, "_check_main_updates", return_value=0
                ) as check:
                    code, output = self.run_update([])
        self.assertEqual(code, 0)
        self.assertIn("Select channel [1/2]:", output)
        check.assert_called_once_with()

    def test_invalid_selection_shows_prompt_again(self):
        with patch.object(cli, "_read_update_selection_key", side_effect=["9", "\x1b"]):
            code, output = self.run_update([])
        self.assertEqual(code, 0)
        self.assertIn("Invalid selection. Choose 1, 2, or press Esc:", output)
        self.assertIn("Update cancelled.", output)


if __name__ == "__main__":
    unittest.main()
