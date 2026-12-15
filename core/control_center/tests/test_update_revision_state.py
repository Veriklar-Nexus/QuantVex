"""Offline tests for persistent Main revision tracking."""
from __future__ import annotations

import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.control_center.update.revision_state import (
    load_revision_state,
    local_changes,
    write_revision_state,
)


class RevisionStateTests(unittest.TestCase):
    def test_round_trip_tracks_applied_commit_and_file_hashes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            write_revision_state(root, "a" * 40, {"core/app.py": "b" * 64})
            state = load_revision_state(root)
            if state is None:
                self.fail("Written revision state must be loadable.")
            self.assertEqual(state["commit"], "a" * 40)
            self.assertEqual(state["files"], {"core/app.py": "b" * 64})

    def test_detects_local_edits_against_installed_baseline(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(["git", "init", str(root)], capture_output=True, check=True)
            target = root / "core/app.py"
            target.parent.mkdir()
            target.write_text("locally edited", encoding="utf-8")
            state = {"files": {"core/app.py": "0" * 64}}
            self.assertEqual(local_changes(root, state), {"core/app.py"})

    def test_clean_files_match_baseline(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(["git", "init", str(root)], capture_output=True, check=True)
            target = root / "core/app.py"
            target.parent.mkdir()
            target.write_text("clean", encoding="utf-8")
            digest = hashlib.sha256(b"clean").hexdigest()
            self.assertEqual(local_changes(root, {"files": {"core/app.py": digest}}), set())


    def test_ignores_product_version_edits_for_main_with_or_without_baseline(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(["git", "init", str(root)], capture_output=True, check=True)
            version = root / "core/control_center/app/version.json"
            version.parent.mkdir(parents=True)
            version.write_text('{"product":"QuantVex","version":"0.0.3-alpha1"}', encoding="utf-8")
            other = root / "core/control_center/app.py"
            other.write_text("local source edit", encoding="utf-8")
            version_name = "core/control_center/app/version.json"
            self.assertEqual(local_changes(root, None), {"core/control_center/app.py"})
            self.assertEqual(
                local_changes(root, {"files": {version_name: "0" * 64}}),
                {"core/control_center/app.py"},
            )

    def test_large_file_hashing_does_not_use_read_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(["git", "init", str(root)], capture_output=True, check=True)
            target = root / "core/large.bin"
            target.parent.mkdir()
            content = b"QuantVex streaming hash test" * 100_000
            target.write_bytes(content)
            expected = hashlib.sha256(content).hexdigest()
            with patch.object(Path, "read_bytes", side_effect=AssertionError("whole-file read is not allowed")):
                self.assertEqual(local_changes(root, {"files": {"core/large.bin": expected}}), set())


if __name__ == "__main__":
    unittest.main()
