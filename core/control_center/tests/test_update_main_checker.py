"""Offline tests for exact Main branch commit discovery."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from core.control_center.update.main_checker import (
    MAIN_COMMIT_URL,
    MainCheckError,
    check_latest_main,
)
from core.control_center.update.revision_state import write_revision_state


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        body = json.dumps(self.payload).encode("utf-8")
        return body if size < 0 else body[:size]


class MainCheckerTests(unittest.TestCase):
    local_sha = "a" * 40
    remote_sha = "b" * 40

    def payload(self, sha):
        return {
            "sha": sha,
            "html_url": f"https://github.com/Veriklar-Nexus/QuantVex/commit/{sha}",
            "commit": {
                "message": "Implement feature\n\nMore details",
                "author": {"date": "2026-12-11T10:00:00Z"},
            },
        }

    def run_git(self, *, dirty=False):
        origin = Mock(returncode=0, stdout="https://github.com/Veriklar-Nexus/QuantVex.git", stderr="")
        head = Mock(returncode=0, stdout=self.local_sha, stderr="")
        status = Mock(returncode=0, stdout=" M local.py" if dirty else "", stderr="")
        return [origin, head, status]

    def test_reports_current_when_exact_commit_matches(self):
        with tempfile.TemporaryDirectory() as temp, patch(
            "core.control_center.update.main_checker.subprocess.run",
            side_effect=self.run_git(),
        ), patch(
            "core.control_center.update.main_checker.urlopen",
            return_value=FakeResponse(self.payload(self.local_sha)),
        ) as opener:
            result = check_latest_main(Path(temp))
        self.assertEqual(result.status, "current")
        self.assertEqual(result.current_commit, self.local_sha)
        self.assertFalse(result.working_tree_dirty)
        self.assertEqual(opener.call_args.args[0].full_url, MAIN_COMMIT_URL)

    def test_reports_different_remote_commit_as_available(self):
        with tempfile.TemporaryDirectory() as temp, patch(
            "core.control_center.update.main_checker.subprocess.run",
            side_effect=self.run_git(dirty=True),
        ), patch(
            "core.control_center.update.main_checker.urlopen",
            return_value=FakeResponse(self.payload(self.remote_sha)),
        ):
            result = check_latest_main(Path(temp))
        self.assertEqual(result.status, "available")
        self.assertEqual(result.latest_commit, self.remote_sha)
        self.assertTrue(result.working_tree_dirty)
        self.assertEqual(result.commit_message, "Implement feature")

    def test_uses_recorded_installed_revision_after_archive_update(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "core/app.py"
            target.parent.mkdir()
            target.write_text("installed source", encoding="utf-8")
            digest = hashlib.sha256(b"installed source").hexdigest()
            write_revision_state(root, self.local_sha, {"core/app.py": digest})
            with patch(
                "core.control_center.update.main_checker.subprocess.run",
                side_effect=[
                    Mock(returncode=0, stdout="https://github.com/Veriklar-Nexus/QuantVex.git", stderr=""),
                    Mock(returncode=0, stdout=b"", stderr=b""),
                    Mock(returncode=0, stdout=b"", stderr=b""),
                ],
            ), patch(
                "core.control_center.update.main_checker.urlopen",
                return_value=FakeResponse(self.payload(self.local_sha)),
            ):
                result = check_latest_main(root)
        self.assertEqual(result.status, "current")
        self.assertEqual(result.current_commit, self.local_sha)
        self.assertFalse(result.working_tree_dirty)


    def test_fallback_dirty_detection_ignores_product_version_metadata(self):
        commands = [
            Mock(returncode=0, stdout="https://github.com/Veriklar-Nexus/QuantVex.git", stderr=""),
            Mock(returncode=0, stdout=self.local_sha, stderr=""),
            Mock(returncode=0, stdout=" M core/control_center/app/version.json", stderr=""),
        ]
        with tempfile.TemporaryDirectory() as temp, patch(
            "core.control_center.update.main_checker.subprocess.run",
            side_effect=commands,
        ), patch(
            "core.control_center.update.main_checker.urlopen",
            return_value=FakeResponse(self.payload(self.local_sha)),
        ):
            result = check_latest_main(Path(temp))
        self.assertEqual(result.status, "current")
        self.assertFalse(result.working_tree_dirty)

    def test_rejects_missing_local_git_revision(self):
        origin = Mock(returncode=0, stdout="https://github.com/Veriklar-Nexus/QuantVex.git", stderr="")
        failed = Mock(returncode=128, stdout="", stderr="not a git repository")
        with tempfile.TemporaryDirectory() as temp, patch(
            "core.control_center.update.main_checker.subprocess.run",
            side_effect=[origin, failed],
        ), self.assertRaises(MainCheckError):
            check_latest_main(Path(temp))


    def test_rejects_non_official_git_origin(self):
        foreign = Mock(returncode=0, stdout="https://example.com/other/repo.git", stderr="")
        with tempfile.TemporaryDirectory() as temp, patch(
            "core.control_center.update.main_checker.subprocess.run",
            return_value=foreign,
        ), self.assertRaisesRegex(MainCheckError, "official QuantVex repository"):
            check_latest_main(Path(temp))

    def test_rejects_oversized_github_response(self):
        class OversizedResponse(FakeResponse):
            def read(self, size=-1):
                return b"x" * (size if size >= 0 else 5 * 1024 * 1024 + 1)

        with tempfile.TemporaryDirectory() as temp, patch(
            "core.control_center.update.main_checker.subprocess.run",
            side_effect=self.run_git(),
        ), patch(
            "core.control_center.update.main_checker.urlopen",
            return_value=OversizedResponse({}),
        ), self.assertRaisesRegex(MainCheckError, "exceeded the allowed size"):
            check_latest_main(Path(temp))

    def test_rejects_untrusted_commit_url(self):
        payload = self.payload(self.remote_sha)
        payload["html_url"] = "https://example.com/commit/" + self.remote_sha
        with tempfile.TemporaryDirectory() as temp, patch(
            "core.control_center.update.main_checker.subprocess.run",
            side_effect=self.run_git(),
        ), patch(
            "core.control_center.update.main_checker.urlopen",
            return_value=FakeResponse(payload),
        ), self.assertRaises(MainCheckError):
            check_latest_main(Path(temp))


if __name__ == "__main__":
    unittest.main()
