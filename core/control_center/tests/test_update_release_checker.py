"""Offline tests for the read-only QuantVex release checker."""
from __future__ import annotations

import json
import unittest
from email.message import Message
from io import BytesIO
from urllib.error import HTTPError

from core.control_center.update.release_checker import (
    ReleaseCheckError,
    _is_newer,
    check_available_releases,
    check_latest_release,
)


class FakeResponse:
    def __init__(self, payload: dict | list[dict]):
        self.body = BytesIO(json.dumps(payload).encode("utf-8"))

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, size=-1):
        return self.body.read(size)


def release_payload(tag: str = "v0.0.2", **overrides) -> dict:
    payload = {
        "tag_name": tag,
        "name": "QuantVex release",
        "draft": False,
        "prerelease": False,
        "html_url": f"https://github.com/Veriklar-Nexus/QuantVex/releases/tag/{tag}",
        "published_at": "2026-12-11T00:00:00Z",
    }
    payload.update(overrides)
    return payload


class ReleaseCheckerTests(unittest.TestCase):
    def test_catalog_returns_latest_release_per_stage(self):
        payload = [
            release_payload("v1.2.0"),
            release_payload("v1.3.0-beta.1", prerelease=True),
            release_payload("v1.3.1-beta.1", prerelease=True),
            release_payload("v1.2.0-alpha.2", prerelease=True),
            release_payload("v1.2.0-alpha.1", prerelease=True),
        ]
        releases = check_available_releases(
            "1.1.0",
            opener=lambda *_args, **_kwargs: FakeResponse(payload),
        )
        self.assertEqual(
            [(item.result.tag_name, item.stage) for item in releases.releases],
            [
                ("v1.2.0", "Stable"),
                ("v1.2.0-alpha.2", "Alpha"),
                ("v1.3.1-beta.1", "Beta"),
            ],
        )

    def test_catalog_excludes_drafts_and_releases_not_newer_than_current(self):
        payload = [
            release_payload("v1.0.0"),
            release_payload("v1.2.0", draft=True),
        ]
        releases = check_available_releases(
            "1.1.0",
            opener=lambda *_args, **_kwargs: FakeResponse(payload),
        )
        self.assertEqual(releases.releases, ())
        self.assertTrue(releases.has_published_releases)

    def test_catalog_reports_when_repository_has_no_published_releases(self):
        catalog = check_available_releases(
            "1.1.0",
            opener=lambda *_args, **_kwargs: FakeResponse([]),
        )
        self.assertEqual(catalog.releases, ())
        self.assertFalse(catalog.has_published_releases)

    def test_catalog_rejects_mismatched_prerelease_metadata(self):
        payload = [release_payload("v1.2.0-beta.1", prerelease=False)]
        with self.assertRaises(ReleaseCheckError):
            check_available_releases(
                "1.1.0",
                opener=lambda *_args, **_kwargs: FakeResponse(payload),
            )

    def test_detects_newer_stable_release(self):
        result = check_latest_release(
            "0.0.1-alpha.1",
            opener=lambda *_args, **_kwargs: FakeResponse(release_payload()),
        )
        self.assertEqual(result.status, "available")
        self.assertEqual(result.latest_version, "0.0.2")
        self.assertTrue(result.update_available)

    def test_stable_release_is_newer_than_same_version_prerelease(self):
        result = check_latest_release(
            "0.0.1-alpha.1",
            opener=lambda *_args, **_kwargs: FakeResponse(release_payload("v0.0.1")),
        )
        self.assertEqual(result.status, "available")

    def test_reports_current_when_versions_match(self):
        result = check_latest_release(
            "0.0.2",
            opener=lambda *_args, **_kwargs: FakeResponse(release_payload("v0.0.2")),
        )
        self.assertEqual(result.status, "current")
        self.assertFalse(result.update_available)

    def test_reports_no_release_on_github_404(self):
        def missing_release(*_args, **_kwargs):
            raise HTTPError(
                "https://api.github.com/releases/latest",
                404,
                "Not Found",
                Message(),
                None,
            )

        result = check_latest_release("0.0.1-alpha.1", opener=missing_release)
        self.assertEqual(result.status, "none")

    def test_rejects_prerelease_even_if_api_marks_it_as_latest(self):
        with self.assertRaises(ReleaseCheckError):
            check_latest_release(
                "0.0.1",
                opener=lambda *_args, **_kwargs: FakeResponse(
                    release_payload("v0.0.2-beta.1", prerelease=True)
                ),
            )

    def test_rejects_oversized_github_release_response(self):
        class OversizedResponse(FakeResponse):
            def read(self, size=-1):
                return b"x" * (size if size >= 0 else 5 * 1024 * 1024 + 1)

        with self.assertRaisesRegex(ReleaseCheckError, "exceeded the allowed size"):
            check_latest_release("0.0.1", opener=lambda *_args, **_kwargs: OversizedResponse({}))

    def test_rejects_untrusted_release_url(self):
        with self.assertRaises(ReleaseCheckError):
            check_latest_release(
                "0.0.1",
                opener=lambda *_args, **_kwargs: FakeResponse(
                    release_payload(html_url="https://example.com/release")
                ),
            )

    def test_semver_prerelease_ordering(self):
        self.assertTrue(_is_newer("1.0.0", "1.0.0-rc.1"))
        self.assertTrue(_is_newer("1.0.0-rc.2", "1.0.0-rc.1"))
        self.assertFalse(_is_newer("1.0.0-rc.1", "1.0.0"))

    def test_rejects_invalid_installed_version(self):
        with self.assertRaises(ReleaseCheckError):
            check_latest_release(
                "not-a-version",
                opener=lambda *_args, **_kwargs: FakeResponse(release_payload()),
            )


    def test_returns_uploaded_asset_metadata_for_download_manager(self):
        asset_name = "QuantVex-0.0.2-windows-x86_64.zip"
        digest = "sha256:" + ("a" * 64)
        payload = release_payload(assets=[{
            "name": asset_name,
            "browser_download_url": f"https://github.com/Veriklar-Nexus/QuantVex/releases/download/v0.0.2/{asset_name}",
            "digest": digest,
            "size": 1234,
            "state": "uploaded",
        }])
        result = check_latest_release(
            "0.0.1-alpha.1",
            opener=lambda *_args, **_kwargs: FakeResponse(payload),
        )
        self.assertEqual(len(result.assets), 1)
        self.assertEqual(result.assets[0].name, asset_name)
        self.assertEqual(result.assets[0].digest, digest)
        self.assertEqual(result.assets[0].size, 1234)

    def test_rejects_release_asset_url_outside_official_download_path(self):
        asset_name = "QuantVex-0.0.2-windows-x86_64.zip"
        payload = release_payload(assets=[{
            "name": asset_name,
            "browser_download_url": f"https://example.com/{asset_name}",
            "digest": "sha256:" + ("a" * 64),
            "size": 1234,
            "state": "uploaded",
        }])
        with self.assertRaises(ReleaseCheckError):
            check_latest_release(
                "0.0.1-alpha.1",
                opener=lambda *_args, **_kwargs: FakeResponse(payload),
            )

if __name__ == "__main__":
    unittest.main()
