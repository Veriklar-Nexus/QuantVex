"""Tests for shared lifecycle identity and repair planning."""

from __future__ import annotations

from pathlib import Path

from installation.context import load_installation_context
from installation.manifest import build_manifest, write_manifest
from repair import RepairScope, RepairTarget, plan_repair


def make_layout(root: Path) -> dict[str, Path]:
    data_root = root / "data"
    registration = data_root / "registration"
    registration.mkdir(parents=True)
    return {
        "root": root,
        "dev_root": root / "dev",
        "data_root": data_root,
        "registration": registration,
    }


def test_first_setup_detects_developer_from_dev_directory(tmp_path: Path) -> None:
    layout = make_layout(tmp_path)
    layout["dev_root"].mkdir()

    context = load_installation_context(layout)

    assert context.is_developer
    assert context.channel == "main"
    assert context.commit_id is None
    assert not context.manifest_exists


def test_first_setup_detects_user_when_dev_directory_is_absent(
    tmp_path: Path,
) -> None:
    layout = make_layout(tmp_path)

    context = load_installation_context(layout)

    assert context.is_user
    assert context.channel == "release"
    assert context.commit_id is None
    assert not context.manifest_exists


def test_existing_manifest_is_authoritative_for_installation_type(
    tmp_path: Path,
) -> None:
    layout = make_layout(tmp_path)
    layout["dev_root"].mkdir()
    manifest = build_manifest(
        layout,
        installation_type="user",
        channel="release",
        commit_id="a" * 40,
        version="1.2.3",
    )
    write_manifest(layout, manifest)

    context = load_installation_context(layout)

    assert context.is_user
    assert context.commit_id == "a" * 40
    assert context.version == "1.2.3"
    assert context.manifest_exists


def test_repair_plan_keeps_missing_and_defined_state_scopes_separate(
    tmp_path: Path,
) -> None:
    layout = make_layout(tmp_path)
    context = load_installation_context(layout)
    target = RepairTarget(
        component="core",
        item="application/control_center/cli.py",
        expected_checksum="abc123",
    )

    missing = plan_repair(context, RepairScope.MISSING_ITEMS, (target,))
    restore = plan_repair(context, RepairScope.RESTORE_DEFINED_STATE, (target,))

    assert missing.scope is RepairScope.MISSING_ITEMS
    assert restore.scope is RepairScope.RESTORE_DEFINED_STATE
    assert missing.expected_commit_id is None
    assert missing.installation_type == "user"
