"""Download and safely stage an exact GitHub Main commit snapshot."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import stat
import tempfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .hashing import sha256_file
from .main_checker import GITHUB_REPOSITORY, MainCheckResult

USER_AGENT = "QuantVex-Main-Download-Manager"
MAX_ARCHIVE_SIZE = 8 * 1024 * 1024 * 1024
MAX_EXPANDED_SIZE = 16 * 1024 * 1024 * 1024
MAX_ENTRIES = 200_000
CHUNK_SIZE = 1024 * 1024
ALLOWED_HOSTS = {"api.github.com", "codeload.github.com"}
_SHA = re.compile(r"^[0-9a-f]{40}$")


class MainDownloadError(RuntimeError):
    """Raised when the Main source snapshot cannot be downloaded safely."""


@dataclass(frozen=True)
class DownloadedMain:
    commit: str
    commit_url: str
    staging_directory: Path
    source_directory: Path
    archive_path: Path
    sha256: str
    size: int
    file_count: int
    file_hashes: dict[str, str]


def _safe_member(name: str) -> tuple[str, ...]:
    if not isinstance(name, str) or not name or "\x00" in name or "\\" in name:
        raise MainDownloadError("The Main archive contains an invalid path.")
    if name.startswith("/") or PurePosixPath(name).is_absolute() or PureWindowsPath(name).drive:
        raise MainDownloadError("The Main archive contains an absolute path.")
    value = name.rstrip("/")
    parts = tuple(value.split("/"))
    if not value or any(part in {"", ".", ".."} for part in parts):
        raise MainDownloadError("The Main archive contains an unsafe path.")
    return parts


def download_main_snapshot(
    result: MainCheckResult,
    project_root: Path,
    *,
    opener: Callable[..., Any] | None = None,
    timeout: float = 30.0,
) -> DownloadedMain:
    """Download an immutable commit-addressed GitHub ZIP into local staging.

    This function never extracts into or modifies the installed project tree.
    """
    if result.status != "available" or not _SHA.fullmatch(result.latest_commit):
        raise MainDownloadError("The selected Main revision is not an available verified commit.")
    expected_commit_url = f"https://github.com/{GITHUB_REPOSITORY}/commit/{result.latest_commit}"
    if result.commit_url != expected_commit_url:
        raise MainDownloadError("The selected Main commit URL is not the official repository URL.")

    try:
        root = Path(project_root).resolve(strict=True)
    except OSError as exc:
        raise MainDownloadError("The QuantVex project root cannot be resolved.") from exc
    if not root.is_dir():
        raise MainDownloadError("The QuantVex project root is not a directory.")

    staging_parent = root / "essentials" / "runtime" / "temp" / "update" / "main"
    try:
        staging_parent.mkdir(parents=True, exist_ok=True)
        if not staging_parent.resolve().is_relative_to(root):
            raise MainDownloadError("The Main staging directory resolves outside the project root.")
        staging = Path(tempfile.mkdtemp(prefix=f"{result.latest_commit[:12]}-", dir=staging_parent))
    except OSError as exc:
        raise MainDownloadError("Could not create the project-local Main staging directory.") from exc

    archive_path = staging / "main-source.zip"
    source_dir = staging / "source"
    url = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/zipball/{result.latest_commit}"
    request = Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }, method="GET")
    open_url = opener or urlopen
    digest = hashlib.sha256()
    total = 0
    try:
        response = open_url(request, timeout=timeout)
        with response:
            final_url = response.geturl() if hasattr(response, "geturl") else url
            parsed = urlparse(final_url)
            if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
                raise MainDownloadError("GitHub redirected the Main snapshot to an untrusted host.")
            with archive_path.open("xb") as output:
                while True:
                    chunk = response.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_ARCHIVE_SIZE:
                        raise MainDownloadError("The Main source archive exceeds the permitted download size.")
                    digest.update(chunk)
                    output.write(chunk)
                output.flush()
                os.fsync(output.fileno())
        if total <= 0:
            raise MainDownloadError("GitHub returned an empty Main source archive.")

        source_dir.mkdir()
        seen: set[str] = set()
        root_name: str | None = None
        expanded = 0
        file_count = 0
        with zipfile.ZipFile(archive_path, "r") as archive:
            infos = archive.infolist()
            if not infos or len(infos) > MAX_ENTRIES:
                raise MainDownloadError("The Main source archive has an invalid number of entries.")
            for info in infos:
                parts = _safe_member(info.filename)
                folded = "/".join(parts).casefold()
                if folded in seen:
                    raise MainDownloadError("The Main archive contains duplicate or case-colliding paths.")
                seen.add(folded)
                if root_name is None:
                    root_name = parts[0]
                if parts[0] != root_name:
                    raise MainDownloadError("The Main archive does not contain one expected source root.")
                mode = (info.external_attr >> 16) & 0xFFFF
                kind = stat.S_IFMT(mode)
                if stat.S_ISLNK(mode) or kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise MainDownloadError("The Main archive contains a link or special file.")
                if info.is_dir():
                    continue
                if len(parts) < 2:
                    raise MainDownloadError("The Main archive contains an unexpected root-level file.")
                expanded += info.file_size
                if expanded > MAX_EXPANDED_SIZE:
                    raise MainDownloadError("The Main source archive expands beyond the permitted size.")
                destination = source_dir.joinpath(*parts[1:])
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info, "r") as src, destination.open("xb") as dst:
                    shutil.copyfileobj(src, dst, length=CHUNK_SIZE)
                file_count += 1
        if file_count == 0 or not (source_dir / "core" / "control_center" / "core" / "cli" / "main.py").is_file():
            raise MainDownloadError("The downloaded Main snapshot does not contain the expected QuantVex source tree.")
        file_hashes = {
            path.relative_to(source_dir).as_posix(): sha256_file(path)
            for path in source_dir.rglob("*")
            if path.is_file() and not path.is_symlink()
        }
        return DownloadedMain(
            commit=result.latest_commit,
            commit_url=result.commit_url,
            staging_directory=staging,
            source_directory=source_dir,
            archive_path=archive_path,
            sha256=digest.hexdigest(),
            size=total,
            file_count=file_count,
            file_hashes=file_hashes,
        )
    except HTTPError as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise MainDownloadError(f"GitHub Main snapshot download failed with HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, OSError, zipfile.BadZipFile, EOFError) as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise MainDownloadError("Could not download or safely inspect the official Main source archive.") from exc
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
