"""Offline tests for safe, commit-pinned Main snapshot downloads."""
from __future__ import annotations

import io
import tempfile
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from core.control_center.update.main_checker import MainCheckResult
from core.control_center.update.main_download_manager import (
    MainDownloadError,
    download_main_snapshot,
)


class FakeResponse:
    def __init__(self, payload: bytes, url: str = "https://api.github.com/repos/Veriklar-Nexus/QuantVex/zipball/" + "b" * 40):
        self.stream = io.BytesIO(payload)
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return self.stream.read(size)

    def geturl(self):
        return self.url


def make_archive(*, unsafe: bool = False) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("Veriklar-Nexus-QuantVex-commit/", "")
        path = "../escape.txt" if unsafe else "Veriklar-Nexus-QuantVex-commit/core/control_center/core/cli/main.py"
        archive.writestr(path, "# Main source snapshot\n")
    return buffer.getvalue()


class MainDownloadManagerTests(unittest.TestCase):
    sha = "b" * 40

    def result(self):
        return MainCheckResult(
            status="available",
            current_commit="a" * 40,
            latest_commit=self.sha,
            commit_url=f"https://github.com/Veriklar-Nexus/QuantVex/commit/{self.sha}",
            commit_message="Test Main update",
            committed_at=None,
            working_tree_dirty=True,
        )

    def test_downloads_exact_commit_into_project_local_staging(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            response = FakeResponse(make_archive())
            with patch.object(Path, "read_bytes", side_effect=AssertionError("whole-file reads are not allowed")):
                result = download_main_snapshot(self.result(), root, opener=Mock(return_value=response))
            self.assertEqual(result.commit, self.sha)
            self.assertEqual(result.file_count, 1)
            self.assertTrue((result.source_directory / "core/control_center/core/cli/main.py").is_file())
            self.assertTrue(result.archive_path.is_file())
            self.assertTrue(result.staging_directory.is_relative_to(root / "essentials/runtime/temp/update/main"))
            self.assertTrue(result.sha256)
            self.assertEqual(
                result.file_hashes["core/control_center/core/cli/main.py"],
                __import__("hashlib").sha256(b"# Main source snapshot\n").hexdigest(),
            )

    def test_rejects_archive_path_traversal_and_cleans_staging(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaises(MainDownloadError):
                download_main_snapshot(self.result(), root, opener=Mock(return_value=FakeResponse(make_archive(unsafe=True))))
            staging = root / "essentials/runtime/temp/update/main"
            self.assertEqual(list(staging.iterdir()), [])

    def test_rejects_non_official_redirect(self):
        with tempfile.TemporaryDirectory() as temp:
            response = FakeResponse(make_archive(), "https://evil.example/archive.zip")
            with self.assertRaises(MainDownloadError):
                download_main_snapshot(self.result(), Path(temp), opener=Mock(return_value=response))

    def test_rejects_invalid_commit_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            invalid = replace(self.result(), latest_commit="not-a-sha")
            with self.assertRaises(MainDownloadError):
                download_main_snapshot(invalid, Path(temp), opener=Mock())


if __name__ == "__main__":
    unittest.main()
