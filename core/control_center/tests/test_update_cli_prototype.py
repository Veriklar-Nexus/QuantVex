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

cli = importlib.import_module("core.control_center.core.cli.main")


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

    def test_bare_update_prompts_then_runs_release_check(self):
        with patch.object(cli, "_check_release_updates", return_value=0) as check:
            code, output = self.run_update([], choice="1")
        self.assertEqual(code, 0)
        self.assertIn("Choose an update channel:", output)
        self.assertIn("  1. Release  - Official published releases", output)
        self.assertIn("  2. Main     - Latest commit from the public Main branch", output)
        self.assertIn("  Press Esc to Exit", output)
        self.assertIn("Select channel [1/2]:", output)
        self.assertNotIn("--release", output)
        check.assert_called_once_with()

    def test_bare_update_escape_cancels_without_changes(self):
        code, output = self.run_update([], choice="\x1b")
        self.assertEqual(code, 0)
        self.assertIn("Update cancelled.", output)

    def test_main_selection_does_not_require_dev_directory(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(cli, "ROOT", Path(temp)), patch.object(
            cli, "_check_main_updates", return_value=0
        ) as check:
            code, output = self.run_update([], choice="2")
        self.assertEqual(code, 0)
        self.assertNotIn("dev/", output)
        check.assert_called_once_with()

    def test_main_selection_dispatches_to_main_checker(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(cli, "ROOT", root), patch.object(
                cli, "_check_main_updates", return_value=0
            ) as check:
                code, output = self.run_update([], choice="2")
        self.assertEqual(code, 0)
        self.assertIn("Choose an update channel:", output)
        check.assert_called_once_with()

    def test_main_current_output_reports_installed_revision(self):
        result = SimpleNamespace(
            status="current",
            current_commit="a" * 40,
            latest_commit="a" * 40,
            commit_message="Current Main revision",
            commit_url="https://github.com/Veriklar-Nexus/QuantVex/commit/" + "a" * 40,
            working_tree_dirty=False,
        )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "dev").mkdir()
            with patch.object(cli, "ROOT", root), patch(
                "core.control_center.update.orchestrator.check_for_main_updates",
                return_value=SimpleNamespace(main=result),
            ):
                output = io.StringIO()
                with redirect_stdout(output):
                    code = cli._check_main_updates()
        self.assertEqual(code, 0)
        self.assertEqual(output.getvalue().strip(), "Great! Your QuantVex is up to date.")

    def test_main_available_reports_versions_without_running_update_stages(self):
        result = SimpleNamespace(
            status="available",
            current_commit="a" * 40,
            latest_commit="b" * 40,
            commit_message="Implement staged update flow",
            commit_url="https://github.com/Veriklar-Nexus/QuantVex/commit/" + "b" * 40,
            working_tree_dirty=True,
        )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "dev").mkdir()
            with patch.object(cli, "ROOT", root), patch(
                "core.control_center.update.orchestrator.check_for_main_updates",
                return_value=SimpleNamespace(main=result),
            ), patch(
                "core.control_center.update.orchestrator.run_main_update"
            ), patch.object(cli, "_read_update_selection_key", return_value="\x1b"):
                output = io.StringIO()
                with redirect_stdout(output):
                    code = cli._check_main_updates()
        self.assertEqual(code, 0)
        self.assertIn("New Update Available.", output.getvalue())
        self.assertIn("Would you like to update?", output.getvalue())
        self.assertIn("1) Update to latest Main (bbbbbbbbbbbb)", output.getvalue())
        self.assertIn("Press Esc to Exit", output.getvalue())
        self.assertIn("Update cancelled. Nothing was changed.", output.getvalue())
        self.assertNotIn("Installed Main commit:", output.getvalue())

    def test_release_available_prompts_without_downloading(self):
        result = SimpleNamespace(
            status="available",
            current_version="0.0.1-alpha.1",
            latest_version="0.0.2",
            release_name="QuantVex Release",
            release_url="https://github.com/Veriklar-Nexus/QuantVex/releases/tag/v0.0.2",
        )
        with patch.object(cli, "load_version", return_value={"version": "0.0.1-alpha.1"}), patch(
            "core.control_center.update.release_checker.check_latest_release",
            return_value=result,
        ), patch(
            "core.control_center.update.orchestrator.download_selected_release"
        ) as download, patch.object(cli, "_read_update_selection_key", return_value="\x1b"):
            output = io.StringIO()
            with redirect_stdout(output):
                code = cli._check_release_updates()
        self.assertEqual(code, 0)
        self.assertIn("New Update Available.", output.getvalue())
        self.assertIn("1) Update to 0.0.2", output.getvalue())
        self.assertIn("Press Esc to Exit", output.getvalue())
        self.assertIn("Update cancelled. Nothing was changed.", output.getvalue())
        self.assertNotIn("Installed version:", output.getvalue())
        download.assert_not_called()

    def test_main_selection_runs_update_action_only_after_confirmation(self):
        with patch.object(cli, "_read_update_selection_key", return_value="1"):
            action = __import__("unittest.mock", fromlist=["Mock"]).Mock()
            output = io.StringIO()
            with redirect_stdout(output):
                code = cli._select_available_update("latest Main (bbbbbbbbbbbb)", update_action=action)
        self.assertEqual(code, 0)
        action.assert_called_once_with()
        self.assertIn("New Update Available.", output.getvalue())

    def test_channel_flags_and_check_flag_are_not_supported(self):
        for args in (["--release"], ["--main"], ["--check"], ["--check", "main"]):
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
        terminal = TerminalBuffer()
        with patch.object(cli.sys, "stdout", terminal):
            cli._clear_update_selection(5)
        self.assertEqual(terminal.getvalue(), "\r\x1b[5A\x1b[J")

    def test_invalid_channel_selection_clears_the_entire_expanded_menu(self):
        class TerminalBuffer(io.StringIO):
            def isatty(self):
                return True

        terminal = TerminalBuffer()
        with patch.object(cli.sys, "stdout", terminal), patch.object(
            cli, "_read_update_selection_key", side_effect=["9", "\x1b"]
        ):
            selected = cli._select_update_channel()
        self.assertIsNone(selected)
        self.assertIn("\r\x1b[5A\x1b[J", terminal.getvalue())

    def test_enter_has_no_effect_and_keeps_menu_open(self):
        with (
            patch.object(cli, "_read_update_selection_key", side_effect=["\r", "2"]),
            tempfile.TemporaryDirectory() as temp,
            patch.object(cli, "ROOT", Path(temp)),
            patch.object(cli, "_check_main_updates", return_value=0) as check,
        ):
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
