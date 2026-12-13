"""Offline tests for Child 2 of the QuantVex update workflow."""
from __future__ import annotations

import hashlib
import io
import json
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from core.control_center.update import orchestrator
from core.control_center.update.download_manager import (
    DownloadedRelease,
    DownloadError,
    download_release,
    expected_asset_name,
)
from core.control_center.update.release_checker import ReleaseAsset, ReleaseCheckResult


class FakeDownloadResponse:
    def __init__(self, payload: bytes, final_url: str, *, content_length: str | None = None):
        self.stream = io.BytesIO(payload)
        self.headers = {"Content-Length": content_length or str(len(payload))}
        self.final_url = final_url

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def geturl(self):
        return self.final_url

    def read(self, size: int = -1):
        return self.stream.read(size)


def build_package(
    *,
    version: str = "0.0.2",
    platform_key: str = "windows-x86_64",
    extra_files: dict[str, bytes] | None = None,
    manifest_overrides: dict | None = None,
    include_manifest: bool = True,
    version_metadata_version: str | None = None,
) -> bytes:
    files = {
        "core/control_center/app/version.json": json.dumps(
            {
                "schema_version": 1,
                "product": "QuantVex",
                "version": version_metadata_version or version,
                "release_stage": "stable",
                "channel": "stable",
            }
        ).encode("utf-8")
    }
    if extra_files:
        files.update(extra_files)
    manifest = {
        "schema_version": 1,
        "product": "QuantVex",
        "version": version,
        "platform": platform_key,
        "files": [
            {
                "path": path,
                "size": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
            }
            for path, content in files.items()
        ],
    }
    if manifest_overrides:
        manifest.update(manifest_overrides)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, content in files.items():
            archive.writestr(path, content)
        if include_manifest:
            archive.writestr("update_manifest.json", json.dumps(manifest).encode("utf-8"))
    return output.getvalue()


def make_release(
    payload: bytes,
    *,
    platform_key: str = "windows-x86_64",
    digest: str | None = None,
    size: int | None = None,
) -> tuple[ReleaseCheckResult, str]:
    version = "0.0.2"
    tag = "v0.0.2"
    asset_name = expected_asset_name(version, platform_key)
    url = f"https://github.com/Veriklar-Nexus/QuantVex/releases/download/{tag}/{asset_name}"
    asset = ReleaseAsset(
        name=asset_name,
        download_url=url,
        digest=digest or f"sha256:{hashlib.sha256(payload).hexdigest()}",
        size=len(payload) if size is None else size,
        state="uploaded",
    )
    release = ReleaseCheckResult(
        status="available",
        current_version="0.0.1-alpha.1",
        latest_version=version,
        tag_name=tag,
        assets=(asset,),
    )
    return release, url


class DownloadManagerTests(unittest.TestCase):
    def test_downloads_and_verifies_package_inside_project_temp(self):
        payload = build_package()
        release, url = make_release(payload)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            response = FakeDownloadResponse(payload, url)
            result = download_release(
                release,
                root,
                platform_key="windows-x86_64",
                opener=lambda *_args, **_kwargs: response,
            )
            self.assertEqual(result.package_path.read_bytes(), payload)
            self.assertEqual(result.sha256, hashlib.sha256(payload).hexdigest())
            self.assertTrue(result.package_path.is_relative_to(root))
            self.assertEqual(
                result.package_path.parent.parent,
                root / "essentials" / "runtime" / "temp" / "update",
            )
            self.assertEqual(result.manifest["version"], "0.0.2")



    def test_parent_orchestrator_delegates_download_to_child_two(self):
        release = ReleaseCheckResult(
            status="available",
            current_version="0.0.1",
            latest_version="0.0.2",
            tag_name="v0.0.2",
        )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            expected = DownloadedRelease(
                version="0.0.2",
                platform_key="windows-x86_64",
                asset_name="QuantVex-0.0.2-windows-x86_64.zip",
                staging_directory=root / "essentials/runtime/temp/update/stage",
                package_path=root / "essentials/runtime/temp/update/stage/package.zip",
                sha256="a" * 64,
                size=128,
                manifest={"version": "0.0.2"},
            )
            with patch.object(
                orchestrator, "download_release", return_value=expected
            ) as child:
                result = orchestrator.download_selected_release(
                    release,
                    root,
                    platform_key="windows-x86_64",
                )
            self.assertIs(result, expected)
            child.assert_called_once_with(
                release,
                root,
                platform_key="windows-x86_64",
            )

    def test_downloads_and_verifies_linux_tar_gz_package(self):
        version_path = "core/control_center/app/version.json"
        version_bytes = json.dumps({
            "schema_version": 1,
            "product": "QuantVex",
            "version": "0.0.2",
            "release_stage": "stable",
            "channel": "stable",
        }).encode("utf-8")
        manifest = {
            "schema_version": 1,
            "product": "QuantVex",
            "version": "0.0.2",
            "platform": "linux-x86_64",
            "files": [{
                "path": version_path,
                "size": len(version_bytes),
                "sha256": hashlib.sha256(version_bytes).hexdigest(),
            }],
        }
        payload_stream = io.BytesIO()
        with tarfile.open(fileobj=payload_stream, mode="w:gz") as archive:
            for name, content in (
                (version_path, version_bytes),
                ("update_manifest.json", json.dumps(manifest).encode("utf-8")),
            ):
                info = tarfile.TarInfo(name)
                info.size = len(content)
                archive.addfile(info, io.BytesIO(content))
        payload = payload_stream.getvalue()
        release, url = make_release(payload, platform_key="linux-x86_64")
        with tempfile.TemporaryDirectory() as temporary:
            result = download_release(
                release,
                Path(temporary),
                platform_key="linux-x86_64",
                opener=lambda *_args, **_kwargs: FakeDownloadResponse(payload, url),
            )
            self.assertTrue(result.package_path.name.endswith(".tar.gz"))
            self.assertEqual(result.manifest["platform"], "linux-x86_64")

    def test_selects_platform_specific_asset_name(self):
        self.assertEqual(
            expected_asset_name("0.0.2", "windows-arm64"),
            "QuantVex-0.0.2-windows-arm64.zip",
        )
        self.assertEqual(
            expected_asset_name("0.0.2", "linux-x86_64"),
            "QuantVex-0.0.2-linux-x86_64.tar.gz",
        )

    def test_rejects_missing_platform_package_before_creating_temp(self):
        payload = build_package()
        release, _ = make_release(payload)
        with tempfile.TemporaryDirectory() as temporary:
            self.assertRaises(
                DownloadError,
                download_release,
                release,
                Path(temporary),
                platform_key="linux-x86_64",
            )
            self.assertFalse((Path(temporary) / "application").exists())

    def test_rejects_missing_or_invalid_github_digest(self):
        payload = build_package()
        release, _ = make_release(payload, digest=None)
        bad_asset = ReleaseAsset(
            name=release.assets[0].name,
            download_url=release.assets[0].download_url,
            digest=None,
            size=len(payload),
            state="uploaded",
        )
        release = ReleaseCheckResult(
            status=release.status,
            current_version=release.current_version,
            latest_version=release.latest_version,
            tag_name=release.tag_name,
            assets=(bad_asset,),
        )
        with tempfile.TemporaryDirectory() as temporary, self.assertRaisesRegex(DownloadError, "SHA-256 digest"):
            download_release(
                release,
                Path(temporary),
                platform_key="windows-x86_64",
                opener=lambda *_args, **_kwargs: self.fail("must reject before downloading"),
            )

    def test_rejects_digest_mismatch_and_cleans_partial_stage(self):
        payload = build_package()
        release, url = make_release(payload, digest="sha256:" + ("0" * 64))
        with tempfile.TemporaryDirectory() as temporary:
            self.assertRaisesRegex(
                DownloadError,
                "SHA-256 integrity",
                download_release,
                release,
                Path(temporary),
                platform_key="windows-x86_64",
                opener=lambda *_args, **_kwargs: FakeDownloadResponse(payload, url),
            )
            update_temp = Path(temporary) / "essentials" / "runtime" / "temp" / "update"
            self.assertTrue(update_temp.is_dir())
            self.assertEqual(list(update_temp.iterdir()), [])

    def test_rejects_untrusted_redirect_host(self):
        payload = build_package()
        release, _ = make_release(payload)
        with tempfile.TemporaryDirectory() as temporary:
            response = FakeDownloadResponse(payload, "https://example.com/asset.zip")
            with self.assertRaisesRegex(DownloadError, "untrusted host"):
                download_release(
                    release,
                    Path(temporary),
                    platform_key="windows-x86_64",
                    opener=lambda *_args, **_kwargs: response,
                )

    def test_rejects_incomplete_download(self):
        payload = build_package()
        release, url = make_release(payload, size=len(payload) + 1)
        with tempfile.TemporaryDirectory() as temporary, self.assertRaisesRegex(DownloadError, "incomplete"):
            download_release(
                release,
                Path(temporary),
                platform_key="windows-x86_64",
                opener=lambda *_args, **_kwargs: FakeDownloadResponse(
                    payload, url, content_length=str(len(payload) + 1)
                ),
            )

    def test_rejects_archive_path_traversal(self):
        payload = build_package(extra_files={"../outside.txt": b"bad"})
        release, url = make_release(payload)
        with tempfile.TemporaryDirectory() as temporary, self.assertRaisesRegex(DownloadError, "unsafe relative file path"):
            download_release(
                release,
                Path(temporary),
                platform_key="windows-x86_64",
                opener=lambda *_args, **_kwargs: FakeDownloadResponse(payload, url),
            )

    def test_rejects_manifest_targeting_protected_user_data(self):
        payload = build_package(extra_files={"data/private.json": b"private"})
        release, url = make_release(payload)
        with tempfile.TemporaryDirectory() as temporary, self.assertRaisesRegex(DownloadError, "protected user or local data"):
            download_release(
                release,
                Path(temporary),
                platform_key="windows-x86_64",
                opener=lambda *_args, **_kwargs: FakeDownloadResponse(payload, url),
            )

    def test_rejects_archive_files_not_declared_in_manifest(self):
        payload = build_package(extra_files={"core/extra.txt": b"not-listed"})
        # Remove the extra entry from the manifest while retaining it in the archive.
        with zipfile.ZipFile(io.BytesIO(payload), "r") as original:
            version_bytes = original.read("core/control_center/app/version.json")
        manifest = {
            "schema_version": 1,
            "product": "QuantVex",
            "version": "0.0.2",
            "platform": "windows-x86_64",
            "files": [{
                "path": "core/control_center/app/version.json",
                "size": len(version_bytes),
                "sha256": hashlib.sha256(version_bytes).hexdigest(),
            }],
        }
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr("core/control_center/app/version.json", version_bytes)
            archive.writestr("core/extra.txt", b"not-listed")
            archive.writestr("update_manifest.json", json.dumps(manifest))
        altered = output.getvalue()
        release, url = make_release(altered)
        with tempfile.TemporaryDirectory() as temporary, self.assertRaisesRegex(DownloadError, "not declared by its manifest"):
            download_release(
                release,
                Path(temporary),
                platform_key="windows-x86_64",
                opener=lambda *_args, **_kwargs: FakeDownloadResponse(altered, url),
            )

    def test_rejects_manifest_version_or_platform_mismatch(self):
        payload = build_package(manifest_overrides={"version": "0.0.3"})
        release, url = make_release(payload)
        with tempfile.TemporaryDirectory() as temporary, self.assertRaisesRegex(DownloadError, "does not match the selected"):
            download_release(
                release,
                Path(temporary),
                platform_key="windows-x86_64",
                opener=lambda *_args, **_kwargs: FakeDownloadResponse(payload, url),
            )


    def test_rejects_version_metadata_that_does_not_match_release(self):
        payload = build_package(version_metadata_version="0.0.1")
        release, url = make_release(payload)
        with tempfile.TemporaryDirectory() as temporary, self.assertRaisesRegex(DownloadError, "version metadata does not match"):
            download_release(
                release,
                Path(temporary),
                platform_key="windows-x86_64",
                opener=lambda *_args, **_kwargs: FakeDownloadResponse(payload, url),
            )

    def test_rejects_package_without_root_manifest(self):
        payload = build_package(include_manifest=False)
        release, url = make_release(payload)
        with tempfile.TemporaryDirectory() as temporary, self.assertRaisesRegex(DownloadError, "does not contain update_manifest"):
            download_release(
                release,
                Path(temporary),
                platform_key="windows-x86_64",
                opener=lambda *_args, **_kwargs: FakeDownloadResponse(payload, url),
            )


if __name__ == "__main__":
    unittest.main()
