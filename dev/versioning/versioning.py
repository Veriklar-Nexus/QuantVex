#!/usr/bin/env python3
"""Local-only QuantVex development version and Git history manager."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION_FILE = ROOT / "application" / "control_center" / "app" / "version.json"
HISTORY_FILE = Path(__file__).resolve().parent / "version_history.json"
HOOKS_DIR = Path(__file__).resolve().parent / "hooks"


def now() -> str:
    return datetime.now(UTC).isoformat()


def git(*args: str, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=ROOT, input=input_text, text=True,
        capture_output=True, check=False,
    )


def git_text(*args: str) -> str:
    result = git(*args)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"Git command failed: {' '.join(args)}")
    return result.stdout.strip()


def load_product_version() -> dict:
    with VERSION_FILE.open("r", encoding="utf-8-sig") as stream:
        data = json.load(stream)
    for key in ("product", "version", "release_stage", "channel"):
        if not data.get(key):
            raise ValueError(f"Missing '{key}' in application/control_center/app/version.json")
    return data


def load_history() -> dict:
    if not HISTORY_FILE.is_file():
        raise FileNotFoundError("Version history is not initialized. Run: python dev/versioning/versioning.py initialize")
    with HISTORY_FILE.open("r", encoding="utf-8-sig") as stream:
        return json.load(stream)


def save_history(data: dict) -> None:
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = HISTORY_FILE.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(HISTORY_FILE)


def remote_refs() -> list[dict]:
    output = git_text(
        "for-each-ref", "--format=%(refname)%1f%(objectname)", "refs/remotes"
    )
    refs = []
    for line in output.splitlines():
        if not line:
            continue
        full_name, commit = line.split("\x1f", 1)
        if full_name.endswith("/HEAD"):
            continue
        name = full_name.removeprefix("refs/remotes/")
        refs.append({"name": name, "commit": commit})
    return refs


def is_ancestor(commit: str, ref: str) -> bool:
    return git("merge-base", "--is-ancestor", commit, ref).returncode == 0


def commit_rows() -> list[dict]:
    output = git_text(
        "log", "--all", "--reverse",
        "--format=%H%x1f%aI%x1f%an%x1f%s",
    )
    rows = []
    for line in output.splitlines():
        if not line:
            continue
        commit_hash, authored_at, author, subject = line.split("\x1f", 3)
        rows.append({
            "hash": commit_hash,
            "short_hash": commit_hash[:12],
            "authored_at": authored_at,
            "author": author,
            "subject": subject,
        })
    return rows


def development_version(product_version: str, build: int) -> str:
    base = product_version.split("+", 1)[0]
    return f"{base}+dev.{build}"


def initialize() -> int:
    if HISTORY_FILE.exists():
        print("Version history already exists; it was not overwritten.")
        return 0
    product = load_product_version()
    refs = remote_refs()
    commits = commit_rows()
    for number, item in enumerate(commits, start=1):
        item["development_build"] = number
        item["remote_refs"] = [
            ref["name"] for ref in refs if is_ancestor(item["hash"], ref["name"])
        ]
    head = git_text("rev-parse", "HEAD")
    data = {
        "schema_version": 1,
        "product": product["product"],
        "product_version_at_initialization": product["version"],
        "initialized_at": now(),
        "current_commit": head,
        "development_build": len(commits),
        "development_version": development_version(product["version"], len(commits)),
        "commit_history": commits,
        "push_history": [],
        "baseline_remote_refs": [
            {"name": ref["name"], "commit": ref["commit"], "observed_at": now()}
            for ref in refs
        ],
        "history_notes": [
            "Commit history was imported from locally available Git objects at initialization.",
            "Historical push events cannot be reconstructed reliably from Git refs; push_history starts now.",
            "baseline_remote_refs records the remote-tracking state observed at initialization, not historical push events."
        ],
    }
    save_history(data)
    print(f"Imported {len(commits)} commits.")
    print(f"Development version: {data['development_version']}")
    print(f"Observed {len(refs)} remote-tracking refs; historical push events were not fabricated.")
    return 0


def record_commit() -> int:
    data = load_history()
    known = {item["hash"] for item in data["commit_history"]}
    refs = remote_refs()
    added = []
    for row in commit_rows():
        if row["hash"] in known:
            continue
        build = max((item.get("development_build", 0) for item in data["commit_history"]), default=0) + 1
        row["development_build"] = build
        row["remote_refs"] = [
            ref["name"] for ref in refs if is_ancestor(row["hash"], ref["name"])
        ]
        data["commit_history"].append(row)
        known.add(row["hash"])
        added.append(row)
    if not added:
        return 0
    product = load_product_version()
    data["current_commit"] = git_text("rev-parse", "HEAD")
    data["development_build"] = max(
        item.get("development_build", 0) for item in data["commit_history"]
    )
    data["development_version"] = development_version(
        product["version"], data["development_build"]
    )
    data["last_commit_recorded_at"] = now()
    save_history(data)
    print(f"Recorded {len(added)} new commit(s); development version is {data['development_version']}.")
    return 0


def record_push(remote_name: str) -> int:
    data = load_history()
    raw = sys.stdin.read()
    ref_updates = []
    for line in raw.splitlines():
        fields = line.split()
        if len(fields) != 4:
            continue
        local_ref, local_sha, remote_ref, remote_sha = fields
        if not local_sha or set(local_sha) == {"0"}:
            continue
        if remote_sha and set(remote_sha) != {"0"}:
            result = git("rev-list", "--reverse", f"{remote_sha}..{local_sha}")
        else:
            result = git("rev-list", "--reverse", local_sha)
        commits = result.stdout.splitlines() if result.returncode == 0 else []
        ref_updates.append({
            "local_ref": local_ref,
            "remote_ref": remote_ref,
            "from_commit": None if set(remote_sha or "0") == {"0"} else remote_sha,
            "to_commit": local_sha,
            "commits": commits,
            "status": "pending_confirmation",
        })
    if ref_updates:
        data["push_history"].append({
            "push_id": len(data["push_history"]) + 1,
            "attempted_at": now(),
            "remote": remote_name,
            "ref_updates": ref_updates,
            "confirmation_note": "Captured by Git pre-push hook; success is confirmed after the corresponding remote-tracking refs are updated and synchronized."
        })
        save_history(data)
        print(f"Recorded push attempt #{len(data['push_history'])} for {remote_name} ({len(ref_updates)} ref update(s)).")
    return 0


def sync_history(fetch: bool = False) -> int:
    data = load_history()
    if fetch:
        result = git("fetch", "--all", "--quiet", "--no-tags")
        if result.returncode:
            print(result.stderr.strip() or "Git fetch failed.", file=sys.stderr)
            return result.returncode
    refs = {ref["name"]: ref["commit"] for ref in remote_refs()}
    changed = 0
    known_commits = {item["hash"] for item in data["commit_history"]}
    for row in commit_rows():
        if row["hash"] in known_commits:
            continue
        build = max((item.get("development_build", 0) for item in data["commit_history"]), default=0) + 1
        row["development_build"] = build
        row["remote_refs"] = [
            ref_name for ref_name in refs
            if is_ancestor(row["hash"], f"refs/remotes/{ref_name}")
        ]
        data["commit_history"].append(row)
        known_commits.add(row["hash"])
    for push in data["push_history"]:
        for update in push["ref_updates"]:
            if update["status"] == "confirmed":
                continue
            remote_branch = update["remote_ref"].removeprefix("refs/heads/")
            tracking_ref = f"{push['remote']}/{remote_branch}"
            if tracking_ref in refs and is_ancestor(update["to_commit"], f"refs/remotes/{tracking_ref}"):
                update["status"] = "confirmed"
                update["confirmed_at"] = now()
                update["confirmed_by_ref"] = tracking_ref
                changed += 1
                for commit_hash in update["commits"]:
                    for commit in data["commit_history"]:
                        if commit["hash"] == commit_hash and tracking_ref not in commit["remote_refs"]:
                            commit["remote_refs"].append(tracking_ref)
    latest = git_text("rev-parse", "HEAD")
    data["current_commit"] = latest
    data["development_build"] = max(
        (item.get("development_build", 0) for item in data["commit_history"]), default=0
    )
    product = load_product_version()
    data["development_version"] = development_version(
        product["version"], data["development_build"]
    )
    data["last_synchronized_at"] = now()
    data["last_sync_fetched"] = fetch
    save_history(data)
    pending = sum(
        update["status"] != "confirmed"
        for push in data["push_history"] for update in push["ref_updates"]
    )
    print(f"Confirmed {changed} ref update(s); {pending} remain pending.")
    if not fetch:
        print("This sync used existing remote-tracking refs only. Use 'sync --fetch' to refresh them.")
    return 0


def show_status() -> int:
    data = load_history()
    pending = sum(
        update["status"] != "confirmed"
        for push in data["push_history"] for update in push["ref_updates"]
    )
    print("QuantVex Development Versioning")
    print(f"Product version:       {data['product_version_at_initialization']}")
    print(f"Development version:   {data['development_version']}")
    print(f"Recorded commits:      {len(data['commit_history'])}")
    print(f"Recorded push events:  {len(data['push_history'])}")
    print(f"Pending confirmations: {pending}")
    print(f"Current commit:        {data['current_commit'][:12]}")
    print(f"History file:          {HISTORY_FILE.relative_to(ROOT)}")
    return 0


def install_hooks() -> int:
    hooks_path = Path(git_text("rev-parse", "--git-path", "hooks"))
    if not hooks_path.is_absolute():
        hooks_path = ROOT / hooks_path
    hooks_path.mkdir(parents=True, exist_ok=True)
    installed = []
    for name in ("post-commit", "pre-push"):
        source = HOOKS_DIR / name
        target = hooks_path / name
        if target.exists():
            existing = target.read_text(encoding="utf-8", errors="replace")
            if "QuantVex versioning hook" not in existing:
                print(f"Preserved existing custom hook: {target.name}")
                continue
        target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        target.chmod(0o755)
        installed.append(name)
    print("Installed hooks: " + (", ".join(installed) if installed else "none"))
    print("Existing non-QuantVex hooks were left untouched.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="QuantVex local development version history")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("initialize", help="Import available commit history and establish a baseline")
    commands.add_parser("record-commit", help="Record the latest local commit (used by hook)")
    push = commands.add_parser("record-push", help="Record a push attempt (used by hook)")
    push.add_argument("remote", nargs="?", default="unknown")
    commands.add_parser("install-hooks", help="Install non-destructive local Git hooks")
    sync = commands.add_parser("sync", help="Reconcile push attempts with known remote refs")
    sync.add_argument("--fetch", action="store_true", help="Fetch remotes before reconciling")
    commands.add_parser("status", help="Show local versioning history status")
    args = parser.parse_args()
    try:
        if args.command == "initialize":
            return initialize()
        if args.command == "record-commit":
            return record_commit()
        if args.command == "record-push":
            return record_push(args.remote)
        if args.command == "install-hooks":
            return install_hooks()
        if args.command == "sync":
            return sync_history(args.fetch)
        if args.command == "status":
            return show_status()
    except (OSError, ValueError, KeyError, json.JSONDecodeError, RuntimeError) as exc:
        print(f"Versioning error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
