"""Child 2: download and verify the platform-specific QuantVex release package."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import tarfile
import tempfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from ..platform_utils import get_platform_info
from .release_checker import ReleaseAsset, ReleaseCheckResult

USER_AGENT = "QuantVex-Download-Manager"
CHUNK_SIZE = 1024 * 1024
MAX_PACKAGE_SIZE = 8 * 1024 * 1024 * 1024
MAX_EXPANDED_SIZE = 16 * 1024 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 200_000
MAX_MANIFEST_SIZE = 1024 * 1024
MAX_VERSION_METADATA_SIZE = 64 * 1024
ALLOWED_REDIRECT_HOSTS = {
    "github.com",
    "release-assets.githubusercontent.com",
    "objects.githubusercontent.com",
}
PROTECTED_PREFIXES = (
    "data/",
    ".git/",
    "dev/",
    "essentials/runtime/state/",
    "essentials/runtime/temp/",
    "essentials/runtime/xdg/",
    "essentials/runtime/packages/cache/",
    "essentials/runtime/packages/python-cache/",
)


class DownloadError(RuntimeError):
    """Raised when a release package cannot be downloaded or verified safely."""


@dataclass(frozen=True)
class DownloadedRelease:
    version: str
    platform_key: str
    asset_name: str
    staging_directory: Path
    package_path: Path
    sha256: str
    size: int
    manifest: dict[str, Any]


def current_platform_key() -> str:
    """Return the QuantVex manifest platform key for the current host."""
    try:
        info = get_platform_info()
    except ValueError as exc:
        raise DownloadError(f"Unsupported host for QuantVex updates: {exc}") from exc
    if info.architecture not in {"x86_64", "arm64"}:
        raise DownloadError(
            f"Unsupported architecture for QuantVex updates: {info.architecture or 'unknown'}."
        )
    return info.platform_key


def expected_asset_name(version: str, platform_key: str) -> str:
    """Build the single documented release asset name for this platform."""
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:\+[0-9A-Za-z.-]+)?", version):
        raise DownloadError("The selected release version is not a stable semantic version.")
    if platform_key not in {
        "windows-x86_64", "windows-arm64",
        "linux-x86_64", "linux-arm64",
        "macos-x86_64", "macos-arm64",
    }:
        raise DownloadError(f"Unsupported QuantVex release platform: {platform_key}.")
    suffix = ".zip" if platform_key.startswith("windows-") else ".tar.gz"
    return f"QuantVex-{version}-{platform_key}{suffix}"


def _safe_archive_path(raw_name: str, *, directory: bool = False) -> str:
    if not isinstance(raw_name, str) or not raw_name or "\x00" in raw_name or "\\" in raw_name:
        raise DownloadError("The release archive contains an invalid file path.")
    if raw_name.startswith("/") or PurePosixPath(raw_name).is_absolute() or PureWindowsPath(raw_name).drive:
        raise DownloadError("The release archive contains an absolute file path.")
    value = raw_name.rstrip("/") if directory else raw_name
    parts = value.split("/")
    if not value or any(part in {"", ".", ".."} for part in parts):
        raise DownloadError("The release archive contains an unsafe relative file path.")
    return "/".join(parts)


def _validate_manifest_path(path: Any) -> str:
    if not isinstance(path, str):
        raise DownloadError("The release manifest contains a non-text file path.")
    normalized = _safe_archive_path(path)
    folded = normalized.casefold()
    if folded == "update_manifest.json":
        raise DownloadError("The release manifest cannot list itself as an installable file.")
    if folded.split("/", 1)[0] in {"data", ".git", "dev"}:
        raise DownloadError(f"The release manifest attempts to include protected user or local data: {normalized}.")
    if any(folded == prefix[:-1] or folded.startswith(prefix) for prefix in PROTECTED_PREFIXES):
        raise DownloadError(f"The release manifest attempts to include protected user or local data: {normalized}.")
    return normalized


def _read_manifest_from_zip(archive: zipfile.ZipFile) -> tuple[bytes, dict[str, int], bytes]:
    entries: dict[str, int] = {}
    seen: set[str] = set()
    manifest_bytes: bytes | None = None
    version_bytes: bytes | None = None
    version_path = "core/control_center/app/version.json"
    infos = archive.infolist()
    if len(infos) > MAX_ARCHIVE_ENTRIES:
        raise DownloadError("The release archive contains too many entries.")
    for info in infos:
        is_directory = info.is_dir()
        name = _safe_archive_path(info.filename, directory=is_directory)
        folded = name.casefold()
        if folded in seen:
            raise DownloadError("The release archive contains duplicate or case-colliding paths.")
        seen.add(folded)
        mode = (info.external_attr >> 16) & 0xFFFF
        file_type = stat.S_IFMT(mode)
        if stat.S_ISLNK(mode) or file_type not in (0, stat.S_IFREG, stat.S_IFDIR):
            raise DownloadError("The release archive contains an unsupported link or special file.")
        if is_directory:
            continue
        if name == "update_manifest.json":
            if info.file_size > MAX_MANIFEST_SIZE:
                raise DownloadError("The release manifest is larger than the permitted size.")
            with archive.open(info, "r") as stream:
                manifest_bytes = stream.read(MAX_MANIFEST_SIZE + 1)
            if len(manifest_bytes) > MAX_MANIFEST_SIZE:
                raise DownloadError("The release manifest is larger than the permitted size.")
        elif name == version_path:
            if info.file_size > MAX_VERSION_METADATA_SIZE:
                raise DownloadError("The packaged product version metadata is too large.")
            with archive.open(info, "r") as stream:
                version_bytes = stream.read(MAX_VERSION_METADATA_SIZE + 1)
            if len(version_bytes) > MAX_VERSION_METADATA_SIZE:
                raise DownloadError("The packaged product version metadata is too large.")
            entries[name] = info.file_size
        else:
            entries[name] = info.file_size
    if manifest_bytes is None:
        raise DownloadError("The release package does not contain update_manifest.json at its root.")
    if version_bytes is None:
        raise DownloadError("The package does not contain readable QuantVex version metadata.")
    return manifest_bytes, entries, version_bytes


def _read_manifest_from_tar(archive: tarfile.TarFile) -> tuple[bytes, dict[str, int], bytes]:
    entries: dict[str, int] = {}
    seen: set[str] = set()
    manifest_bytes: bytes | None = None
    version_bytes: bytes | None = None
    version_path = "core/control_center/app/version.json"
    entry_count = 0
    for member in archive:
        entry_count += 1
        if entry_count > MAX_ARCHIVE_ENTRIES:
            raise DownloadError("The release archive contains too many entries.")
        name = _safe_archive_path(member.name, directory=member.isdir())
        folded = name.casefold()
        if folded in seen:
            raise DownloadError("The release archive contains duplicate or case-colliding paths.")
        seen.add(folded)
        if not (member.isfile() or member.isdir()):
            raise DownloadError("The release archive contains an unsupported link or special file.")
        if member.isdir():
            continue
        if name == "update_manifest.json":
            if member.size > MAX_MANIFEST_SIZE:
                raise DownloadError("The release manifest is larger than the permitted size.")
            stream = archive.extractfile(member)
            if stream is None:
                raise DownloadError("The release manifest cannot be read.")
            with stream:
                manifest_bytes = stream.read(MAX_MANIFEST_SIZE + 1)
            if len(manifest_bytes) > MAX_MANIFEST_SIZE:
                raise DownloadError("The release manifest is larger than the permitted size.")
        elif name == version_path:
            if member.size > MAX_VERSION_METADATA_SIZE:
                raise DownloadError("The packaged product version metadata is too large.")
            stream = archive.extractfile(member)
            if stream is None:
                raise DownloadError("The packaged product version metadata cannot be read.")
            with stream:
                version_bytes = stream.read(MAX_VERSION_METADATA_SIZE + 1)
            if len(version_bytes) > MAX_VERSION_METADATA_SIZE:
                raise DownloadError("The packaged product version metadata is too large.")
            entries[name] = member.size
        else:
            entries[name] = member.size
    if manifest_bytes is None:
        raise DownloadError("The release package does not contain update_manifest.json at its root.")
    if version_bytes is None:
        raise DownloadError("The package does not contain readable QuantVex version metadata.")
    return manifest_bytes, entries, version_bytes


def _validate_package_archive(
    package_path: Path,
    *,
    expected_version: str,
    expected_platform: str,
) -> dict[str, Any]:
    try:
        if package_path.name.endswith(".zip"):
            with zipfile.ZipFile(package_path, "r") as archive:
                manifest_bytes, archive_files, version_bytes = _read_manifest_from_zip(archive)
        elif package_path.name.endswith(".tar.gz"):
            with tarfile.open(package_path, "r:gz") as archive:
                manifest_bytes, archive_files, version_bytes = _read_manifest_from_tar(archive)
        else:
            raise DownloadError("The release package has an unsupported archive format.")
    except (OSError, zipfile.BadZipFile, tarfile.TarError, EOFError) as exc:
        raise DownloadError("The downloaded release package is not a readable archive.") from exc

    try:
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DownloadError("The release package manifest is not valid UTF-8 JSON.") from exc
    if not isinstance(manifest, dict):
        raise DownloadError("The release package manifest must be a JSON object.")
    if (
        type(manifest.get("schema_version")) is not int
        or manifest.get("schema_version") != 1
        or manifest.get("product") != "QuantVex"
        or manifest.get("version") != expected_version
        or manifest.get("platform") != expected_platform
    ):
        raise DownloadError("The release package manifest does not match the selected QuantVex release.")

    listed_files = manifest.get("files")
    if not isinstance(listed_files, list) or not listed_files:
        raise DownloadError("The release package manifest does not contain a valid file inventory.")

    manifest_paths: dict[str, int] = {}
    folded_paths: set[str] = set()
    for item in listed_files:
        if not isinstance(item, dict):
            raise DownloadError("The release package manifest contains an invalid file entry.")
        path = _validate_manifest_path(item.get("path"))
        size = item.get("size")
        digest = item.get("sha256")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise DownloadError(f"The release manifest contains an invalid size for {path}.")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            raise DownloadError(f"The release manifest contains an invalid SHA-256 value for {path}.")
        folded = path.casefold()
        if folded in folded_paths:
            raise DownloadError("The release manifest contains duplicate or case-colliding file paths.")
        folded_paths.add(folded)
        manifest_paths[path] = size

    required_version_file = "core/control_center/app/version.json"
    if required_version_file not in manifest_paths:
        raise DownloadError("The release manifest does not include the QuantVex product version metadata.")

    if set(manifest_paths) != set(archive_files):
        missing = sorted(set(manifest_paths) - set(archive_files))
        extra = sorted(set(archive_files) - set(manifest_paths))
        if missing:
            raise DownloadError(f"The release archive is missing a manifest-listed file: {missing[0]}.")
        raise DownloadError(f"The release archive contains a file not declared by its manifest: {extra[0]}.")

    expanded_size = sum(manifest_paths.values())
    if expanded_size > MAX_EXPANDED_SIZE:
        raise DownloadError("The release package expands beyond the permitted total size.")
    for path, expected_size in manifest_paths.items():
        if archive_files[path] != expected_size:
            raise DownloadError(f"The release archive size does not match its manifest for {path}.")

    _validate_product_version_metadata(version_bytes, expected_version=expected_version)
    return manifest


def _validate_product_version_metadata(
    content: bytes,
    *,
    expected_version: str,
) -> None:
    """Confirm the already-read product metadata identifies this exact release."""
    if len(content) > MAX_VERSION_METADATA_SIZE:
        raise DownloadError("The packaged product version metadata is too large.")
    try:
        version_info = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DownloadError("The packaged product version metadata is not valid UTF-8 JSON.") from exc
    if (
        not isinstance(version_info, dict)
        or type(version_info.get("schema_version")) is not int
        or version_info.get("schema_version") != 1
        or version_info.get("product") != "QuantVex"
        or version_info.get("version") != expected_version
        or not isinstance(version_info.get("release_stage"), str)
        or not version_info.get("release_stage")
        or not isinstance(version_info.get("channel"), str)
        or not version_info.get("channel")
    ):
        raise DownloadError("The packaged product version metadata does not match the selected release.")


def _select_asset(release: ReleaseCheckResult, platform_key: str) -> ReleaseAsset:
    if release.status != "available" or not release.latest_version or not release.tag_name:
        raise DownloadError("The selected release is not an available update.")
    if release.tag_name not in {release.latest_version, f"v{release.latest_version}"}:
        raise DownloadError("The selected release tag does not match its version.")
    expected_name = expected_asset_name(release.latest_version, platform_key)
    matches = [asset for asset in release.assets if asset.name == expected_name]
    if not matches:
        raise DownloadError(f"The official release does not contain the required package for {platform_key}.")
    if len(matches) != 1:
        raise DownloadError("The official release contains ambiguous packages for this platform.")
    asset = matches[0]
    if asset.state != "uploaded":
        raise DownloadError("The selected release package has not finished uploading.")
    if not isinstance(asset.digest, str) or not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", asset.digest):
        raise DownloadError("GitHub has not supplied a valid SHA-256 digest for the release package.")
    expected_url = (
        f"https://github.com/Veriklar-Nexus/QuantVex/releases/download/"
        f"{release.tag_name}/{asset.name}"
    )
    if asset.download_url != expected_url:
        raise DownloadError("The selected package URL does not match the official release asset.")
    if (
        not isinstance(asset.size, int)
        or isinstance(asset.size, bool)
        or asset.size <= 0
        or asset.size > MAX_PACKAGE_SIZE
    ):
        raise DownloadError("The selected release package has an invalid or excessive size.")
    return asset


def download_release(
    release: ReleaseCheckResult,
    project_root: Path,
    *,
    platform_key: str | None = None,
    opener: Callable[..., Any] | None = None,
    timeout: float = 30.0,
) -> DownloadedRelease:
    """Download one exact platform package into project-local temp and verify it."""
    selected_platform = platform_key or current_platform_key()
    asset = _select_asset(release, selected_platform)
    digest = asset.digest
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
        raise DownloadError("GitHub has not supplied a valid SHA-256 digest for the release package.")
    expected_digest = digest.partition(":")[2].casefold()
    try:
        root = Path(project_root).resolve(strict=True)
    except OSError as exc:
        raise DownloadError("The QuantVex project root cannot be resolved.") from exc
    if not root.is_dir():
        raise DownloadError("The QuantVex project root is not a directory.")

    temp_parent = root / "essentials" / "runtime" / "temp" / "update"
    try:
        if not temp_parent.resolve().is_relative_to(root):
            raise DownloadError("The update staging directory resolves outside the QuantVex project root.")
        temp_parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise DownloadError("The project-local update staging directory cannot be prepared.") from exc
    if temp_parent.is_symlink() or not temp_parent.resolve().is_relative_to(root):
        raise DownloadError("The update staging directory resolves outside the QuantVex project root.")

    try:
        staging_directory = Path(
            tempfile.mkdtemp(
                prefix=f"{release.latest_version}_{selected_platform}_",
                dir=temp_parent,
            )
        )
    except OSError as exc:
        raise DownloadError("The unique update staging directory cannot be created.") from exc
    package_path = staging_directory / asset.name
    hasher = hashlib.sha256()
    downloaded = 0
    request = Request(
        asset.download_url,
        headers={
            "Accept": "application/octet-stream",
            "User-Agent": USER_AGENT,
        },
        method="GET",
    )
    open_url = opener or urlopen

    try:
        try:
            response = open_url(request, timeout=timeout)
            with response:
                response_status = response.getcode() if hasattr(response, "getcode") else 200
                if response_status not in (None, 200):
                    raise DownloadError(f"GitHub package download returned HTTP {response_status}.")
                final_url = response.geturl() if hasattr(response, "geturl") else asset.download_url
                if not isinstance(final_url, str):
                    raise DownloadError("The release package returned an invalid download location.")
                parsed_final = urlparse(final_url)
                if (
                    parsed_final.scheme != "https"
                    or parsed_final.hostname not in ALLOWED_REDIRECT_HOSTS
                    or parsed_final.username is not None
                    or parsed_final.password is not None
                ):
                    raise DownloadError("The release package download redirected to an untrusted host.")
                headers = getattr(response, "headers", {})
                content_length = headers.get("Content-Length") if hasattr(headers, "get") else None
                if content_length:
                    try:
                        if int(content_length) != asset.size:
                            raise DownloadError("The release package size does not match GitHub's release metadata.")
                    except ValueError as exc:
                        raise DownloadError("The release package returned an invalid Content-Length header.") from exc
                with package_path.open("xb") as output:
                    while True:
                        chunk = response.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        downloaded += len(chunk)
                        if downloaded > asset.size or downloaded > MAX_PACKAGE_SIZE:
                            raise DownloadError("The release package exceeded its declared size.")
                        hasher.update(chunk)
                        output.write(chunk)
                    output.flush()
                    os.fsync(output.fileno())
        except HTTPError as exc:
            exc.close()
            raise DownloadError(f"GitHub package download failed with HTTP {exc.code}.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise DownloadError("Could not download the official QuantVex release package.") from exc

        if downloaded != asset.size:
            raise DownloadError("The downloaded release package is incomplete.")
        actual_digest = hasher.hexdigest()
        if actual_digest.casefold() != expected_digest:
            raise DownloadError("The downloaded release package failed its SHA-256 integrity check.")

        manifest = _validate_package_archive(
            package_path,
            expected_version=release.latest_version or "",
            expected_platform=selected_platform,
        )
        return DownloadedRelease(
            version=release.latest_version or "",
            platform_key=selected_platform,
            asset_name=asset.name,
            staging_directory=staging_directory,
            package_path=package_path,
            sha256=actual_digest,
            size=downloaded,
            manifest=manifest,
        )
    except Exception:
        try:
            if staging_directory.exists() and staging_directory.parent.resolve().is_relative_to(root):
                shutil.rmtree(staging_directory)
        except OSError:
            pass
        raise
