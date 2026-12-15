"""Read-only discovery of the latest commit on the official Main branch."""
from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

GITHUB_REPOSITORY = "Veriklar-Nexus/QuantVex"
MAIN_COMMIT_URL = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/commits/main"
USER_AGENT = "QuantVex-Main-Checker"
_SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$", re.IGNORECASE)
MAX_GITHUB_RESPONSE_BYTES = 5 * 1024 * 1024


class MainCheckError(RuntimeError):
    """Raised when the local or remote Main revision cannot be verified safely."""


@dataclass(frozen=True)
class MainCheckResult:
    status: str
    current_commit: str
    latest_commit: str
    commit_url: str
    commit_message: str
    committed_at: str | None
    working_tree_dirty: bool

    @property
    def update_available(self) -> bool:
        return self.status == "available"


def _validate_official_origin(project_root: Path) -> None:
    """Require this checkout to originate from the official QuantVex repository."""
    try:
        result = subprocess.run(
            ["git", "-C", str(project_root), "config", "--get", "remote.origin.url"],
            capture_output=True, text=True, timeout=8, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MainCheckError("Could not verify the QuantVex checkout origin.") from exc
    origin = result.stdout.strip().rstrip("/")
    accepted = {
        f"https://github.com/{GITHUB_REPOSITORY}.git".casefold(),
        f"https://github.com/{GITHUB_REPOSITORY}".casefold(),
        f"git@github.com:{GITHUB_REPOSITORY}.git".casefold(),
        f"git@github.com:{GITHUB_REPOSITORY}".casefold(),
        f"ssh://git@github.com/{GITHUB_REPOSITORY}.git".casefold(),
        f"ssh://git@github.com/{GITHUB_REPOSITORY}".casefold(),
    }
    if result.returncode != 0 or origin.casefold() not in accepted:
        raise MainCheckError(
            "Main updates are available only for a Git checkout of the official QuantVex repository."
        )

def _local_revision(project_root: Path) -> tuple[str, bool]:
    """Read the installed Main revision and detect edits against its file baseline."""
    _validate_official_origin(project_root)
    from .revision_state import MAIN_EXCLUDED_PATHS, RevisionStateError, load_revision_state, local_changes

    try:
        state = load_revision_state(project_root)
        if state is not None:
            return state["commit"], bool(local_changes(project_root, state))
    except RevisionStateError as exc:
        raise MainCheckError(str(exc)) from exc

    try:
        head = subprocess.run(
            ["git", "-C", str(project_root), "rev-parse", "--verify", "HEAD"],
            capture_output=True, text=True, timeout=8, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MainCheckError("Could not read the installed Git revision.") from exc
    revision = head.stdout.strip().lower()
    if head.returncode != 0 or not _SHA_PATTERN.fullmatch(revision):
        raise MainCheckError(
            "Main checking requires a Git checkout so the installed commit can be identified."
        )

    try:
        status = subprocess.run(
            ["git", "-C", str(project_root), "status", "--porcelain", "--untracked-files=normal"],
            capture_output=True, text=True, timeout=8, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MainCheckError("Could not inspect the installed checkout's local changes.") from exc
    if status.returncode != 0:
        raise MainCheckError("Could not inspect the installed checkout's local changes.")
    changed_paths = {
        line[3:].replace("\\", "/")
        for line in status.stdout.splitlines()
        if len(line) >= 4 and line[3:]
    }
    changed_paths.difference_update(MAIN_EXCLUDED_PATHS)
    return revision, bool(changed_paths)


def check_latest_main(
    project_root: Path,
    *,
    opener: Callable[..., Any] | None = None,
    timeout: float = 12.0,
) -> MainCheckResult:
    """Compare the local checkout's exact commit with GitHub's current main commit."""
    current, dirty = _local_revision(project_root)
    request = Request(
        MAIN_COMMIT_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        },
        method="GET",
    )
    try:
        response = (opener or urlopen)(request, timeout=timeout)
        with response:
            response_body = response.read(MAX_GITHUB_RESPONSE_BYTES + 1)
            if len(response_body) > MAX_GITHUB_RESPONSE_BYTES:
                raise MainCheckError("GitHub Main commit response exceeded the allowed size.")
            payload = json.loads(response_body.decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 403:
            raise MainCheckError("GitHub refused the Main check (rate limit or access restriction).") from exc
        raise MainCheckError(f"GitHub Main check failed with HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise MainCheckError("Could not connect to the official QuantVex Main branch.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MainCheckError("GitHub returned an unreadable Main commit response.") from exc

    if not isinstance(payload, dict):
        raise MainCheckError("GitHub returned an invalid Main commit record.")
    commit = payload.get("sha")
    if not isinstance(commit, str) or not _SHA_PATTERN.fullmatch(commit):
        raise MainCheckError("GitHub returned an invalid Main commit SHA.")
    commit = commit.lower()

    html_url = payload.get("html_url")
    expected_prefix = f"https://github.com/{GITHUB_REPOSITORY}/commit/"
    if not isinstance(html_url, str):
        raise MainCheckError("GitHub returned an unexpected Main commit URL.")
    parsed_url = urlparse(html_url)
    if (
        parsed_url.scheme != "https"
        or parsed_url.netloc != "github.com"
        or not html_url.startswith(expected_prefix)
        or parsed_url.query
        or parsed_url.fragment
    ):
        raise MainCheckError("GitHub returned an unexpected Main commit URL.")

    commit_data = payload.get("commit")
    if not isinstance(commit_data, dict):
        raise MainCheckError("GitHub returned incomplete Main commit metadata.")
    message = commit_data.get("message")
    if not isinstance(message, str) or not message.strip():
        raise MainCheckError("GitHub returned an empty Main commit message.")
    author = commit_data.get("author")
    committed_at = author.get("date") if isinstance(author, dict) else None
    if isinstance(committed_at, str):
        try:
            datetime.fromisoformat(committed_at)
        except ValueError:
            committed_at = None
    else:
        committed_at = None

    return MainCheckResult(
        status="current" if current == commit else "available",
        current_commit=current,
        latest_commit=commit,
        commit_url=html_url,
        commit_message=message.splitlines()[0][:200],
        committed_at=committed_at,
        working_tree_dirty=dirty,
    )
