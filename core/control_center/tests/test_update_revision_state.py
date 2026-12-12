"""Offline tests for persistent Main revision tracking."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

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
        import hashlib

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(["git", "init", str(root)], capture_output=True, check=True)
            target = root / "core/app.py"
            target.parent.mkdir()
            target.write_text("clean", encoding="utf-8")
            digest = hashlib.sha256(b"clean").hexdigest()
            self.assertEqual(local_changes(root, {"files": {"core/app.py": digest}}), set())


if __name__ == "__main__":
    unittest.main()
