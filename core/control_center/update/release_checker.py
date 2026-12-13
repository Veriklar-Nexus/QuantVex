"""Read-only discovery of the latest official stable QuantVex release."""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

GITHUB_REPOSITORY = "Veriklar-Nexus/QuantVex"
LATEST_RELEASE_URL = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/latest"
USER_AGENT = "QuantVex-Release-Checker"
MAX_GITHUB_RESPONSE_BYTES = 5 * 1024 * 1024


class ReleaseCheckError(RuntimeError):
    """Raised when the official release source cannot be checked safely."""


def _read_json_response(response: Any) -> Any:
    """Read a bounded GitHub API response and decode its JSON payload."""
    body = response.read(MAX_GITHUB_RESPONSE_BYTES + 1)
    if len(body) > MAX_GITHUB_RESPONSE_BYTES:
        raise ReleaseCheckError("GitHub release response exceeded the allowed size.")
    return json.loads(body.decode("utf-8"))


@dataclass(frozen=True)
class ReleaseAsset:
    """Uploaded release asset metadata supplied by GitHub's release API."""

    name: str
    download_url: str
    digest: str | None
    size: int
    state: str


@dataclass(frozen=True)
class ReleaseCheckResult:
    status: str
    current_version: str
    latest_version: str | None = None
    tag_name: str | None = None
    release_name: str | None = None
    release_url: str | None = None
    published_at: str | None = None
    assets: tuple[ReleaseAsset, ...] = ()

    @property
    def update_available(self) -> bool:
        return self.status == "available"


def _parse_semver(value: str) -> tuple[int, int, int, tuple[tuple[int, int | str], ...], bool]:
    """Parse the SemVer subset used by QuantVex release tags."""
    match = re.fullmatch(
        r"v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
        r"(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?",
        value.strip(),
    )
    if not match:
        raise ReleaseCheckError(f"Unsupported version format: {value!r}.")
    major, minor, patch, prerelease = match.groups()
    identifiers: list[tuple[int, int | str]] = []
    if prerelease:
        for item in prerelease.split("."):
            if not item:
                raise ReleaseCheckError(f"Invalid prerelease version: {value!r}.")
            if item.isdigit():
                if len(item) > 1 and item.startswith("0"):
                    raise ReleaseCheckError(f"Invalid numeric prerelease identifier: {value!r}.")
                identifiers.append((0, int(item)))
            else:
                identifiers.append((1, item.casefold()))
    return int(major), int(minor), int(patch), tuple(identifiers), prerelease is None


def _is_newer(candidate: str, installed: str) -> bool:
    new = _parse_semver(candidate)
    old = _parse_semver(installed)
    if new[:3] != old[:3]:
        return new[:3] > old[:3]
    if new[4] != old[4]:
        return new[4]
    if new[4]:
        return False
    for left, right in zip(new[3], old[3]):
        if left != right:
            return left > right
    return len(new[3]) > len(old[3])


def _parse_release_assets(value: Any, tag_name: str) -> tuple[ReleaseAsset, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise ReleaseCheckError("GitHub returned an invalid release asset list.")

    prefix = (
        f"https://github.com/{GITHUB_REPOSITORY}/releases/download/"
        f"{tag_name}/"
    )
    parsed: list[ReleaseAsset] = []
    seen_names: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            raise ReleaseCheckError("GitHub returned an invalid release asset record.")
        name = item.get("name")
        download_url = item.get("browser_download_url")
        state = item.get("state")
        size = item.get("size")
        if state != "uploaded":
            continue
        if (
            not isinstance(name, str)
            or not name
            or name in {".", ".."}
            or "/" in name
            or "\\" in name
            or not isinstance(download_url, str)
            or not download_url.startswith(prefix)
            or not isinstance(size, int)
            or isinstance(size, bool)
            or size <= 0
        ):
            raise ReleaseCheckError("GitHub returned incomplete or unexpected release asset metadata.")
        parsed_url = urlparse(download_url)
        if (
            parsed_url.scheme != "https"
            or parsed_url.hostname != "github.com"
            or parsed_url.query
            or parsed_url.fragment
            or unquote(parsed_url.path.rsplit("/", 1)[-1]) != name
        ):
            raise ReleaseCheckError("A release asset URL does not match its official asset name.")
        if name.casefold() in seen_names:
            raise ReleaseCheckError("GitHub returned duplicate release asset names.")
        seen_names.add(name.casefold())
        digest = item.get("digest")
        parsed.append(
            ReleaseAsset(
                name=name,
                download_url=download_url,
                digest=digest if isinstance(digest, str) else None,
                size=size,
                state=state,
            )
        )
    return tuple(parsed)


@dataclass(frozen=True)
class AvailableRelease:
    """One newest eligible release within a published release stage."""

    stage: str
    result: ReleaseCheckResult


@dataclass(frozen=True)
class ReleaseCatalog:
    """Published release candidates and whether the repository has any releases."""

    releases: tuple[AvailableRelease, ...]
    has_published_releases: bool


def _release_stage(version: str) -> str:
    """Map a SemVer prerelease tag to its user-facing release stage."""
    parsed = _parse_semver(version)
    if parsed[4]:
        return "Stable"
    prerelease = version.split("-", 1)[1].split("+", 1)[0].casefold()
    if "pre-alpha" in prerelease:
        return "Pre-alpha"
    if "alpha" in prerelease:
        return "Alpha"
    if "beta" in prerelease:
        return "Beta"
    if "rc" in prerelease or "release-candidate" in prerelease:
        return "RC"
    return "Pre-release"


def check_available_releases(
    current_version: str,
    *,
    opener: Callable[..., Any] | None = None,
    timeout: float = 12.0,
) -> ReleaseCatalog:
    """Find the newest published update per release stage, including prereleases."""
    _parse_semver(current_version)
    request = Request(
        f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases?per_page=100",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        },
        method="GET",
    )
    open_url = opener or urlopen
    try:
        response = open_url(request, timeout=timeout)
        with response:
            payload = _read_json_response(response)
    except HTTPError as exc:
        if exc.code == 403:
            raise ReleaseCheckError("GitHub refused the release check (rate limit or access restriction).") from exc
        raise ReleaseCheckError(f"GitHub release check failed with HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ReleaseCheckError("Could not connect to the official QuantVex release source.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReleaseCheckError("GitHub returned an unreadable release response.") from exc

    if not isinstance(payload, list):
        raise ReleaseCheckError("GitHub returned an invalid release list.")

    latest_by_stage: dict[str, AvailableRelease] = {}
    for item in payload:
        if not isinstance(item, dict):
            raise ReleaseCheckError("GitHub returned an invalid release record.")
        if item.get("draft") is True:
            continue
        tag = item.get("tag_name")
        if not isinstance(tag, str) or not tag.strip():
            raise ReleaseCheckError("A published release does not contain a version tag.")
        version = tag.strip().removeprefix("v")
        parsed = _parse_semver(version)
        is_prerelease = item.get("prerelease")
        if not isinstance(is_prerelease, bool) or is_prerelease == parsed[4]:
            raise ReleaseCheckError(f"Release prerelease metadata does not match its tag ({tag}).")
        release_url = item.get("html_url")
        if not isinstance(release_url, str) or not release_url.startswith(
            f"https://github.com/{GITHUB_REPOSITORY}/releases/"
        ):
            raise ReleaseCheckError("A release record contains an unexpected release URL.")
        assets = _parse_release_assets(item.get("assets", []), tag)
        if not _is_newer(version, current_version):
            continue
        stage = _release_stage(version)
        result = ReleaseCheckResult(
            status="available",
            current_version=current_version,
            latest_version=version,
            tag_name=tag,
            release_name=item.get("name") if isinstance(item.get("name"), str) else None,
            release_url=release_url,
            published_at=item.get("published_at") if isinstance(item.get("published_at"), str) else None,
            assets=assets,
        )
        previous = latest_by_stage.get(stage)
        if previous is None or _is_newer(version, previous.result.latest_version or ""):
            latest_by_stage[stage] = AvailableRelease(stage=stage, result=result)

    stage_order = {"Stable": 0, "Pre-alpha": 1, "Alpha": 2, "Beta": 3, "RC": 4, "Pre-release": 5}
    return ReleaseCatalog(
        releases=tuple(sorted(latest_by_stage.values(), key=lambda release: stage_order.get(release.stage, 99))),
        has_published_releases=any(
            isinstance(item, dict) and item.get("draft") is not True for item in payload
        ),
    )


def check_latest_release(
    current_version: str,
    *,
    opener: Callable[..., Any] | None = None,
    timeout: float = 12.0,
) -> ReleaseCheckResult:
    """Check GitHub's latest non-draft, non-prerelease release without writing files."""
    _parse_semver(current_version)
    request = Request(
        LATEST_RELEASE_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        },
        method="GET",
    )
    open_url = opener or urlopen
    try:
        response = open_url(request, timeout=timeout)
        with response:
            payload = _read_json_response(response)
    except HTTPError as exc:
        if exc.code == 404:
            exc.close()
            return ReleaseCheckResult(status="none", current_version=current_version)
        if exc.code == 403:
            raise ReleaseCheckError("GitHub refused the release check (rate limit or access restriction).") from exc
        raise ReleaseCheckError(f"GitHub release check failed with HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ReleaseCheckError("Could not connect to the official QuantVex release source.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReleaseCheckError("GitHub returned an unreadable release response.") from exc

    if not isinstance(payload, dict):
        raise ReleaseCheckError("GitHub returned an invalid release record.")
    if payload.get("draft") is True or payload.get("prerelease") is True:
        raise ReleaseCheckError("The release source returned an ineligible release; refusing to use it.")

    tag = payload.get("tag_name")
    if not isinstance(tag, str) or not tag.strip():
        raise ReleaseCheckError("The published release does not contain a version tag.")
    release_version = tag.strip().removeprefix("v")
    if not _parse_semver(release_version)[4]:
        raise ReleaseCheckError("The latest release tag is not a stable version.")
    release_url = payload.get("html_url")
    if release_url is not None and (
        not isinstance(release_url, str)
        or not release_url.startswith(
            "https://github.com/Veriklar-Nexus/QuantVex/releases/"
        )
    ):
        raise ReleaseCheckError("The release record contains an unexpected release URL.")
    assets = _parse_release_assets(payload.get("assets", []), tag.strip())

    status = "available" if _is_newer(release_version, current_version) else "current"
    return ReleaseCheckResult(
        status=status,
        current_version=current_version,
        latest_version=release_version,
        tag_name=tag.strip(),
        release_name=payload.get("name") if isinstance(payload.get("name"), str) else None,
        release_url=release_url,
        published_at=payload.get("published_at") if isinstance(payload.get("published_at"), str) else None,
        assets=assets,
    )
