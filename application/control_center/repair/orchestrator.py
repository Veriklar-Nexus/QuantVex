"""Repair planning and orchestration contracts.

Missing-item restoration and defined-version restoration are deliberately
separate scopes. Execution handlers are added by the relevant component
subsystems; this module establishes their shared contract.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from installation.context import InstallationContext


class RepairScope(StrEnum):
    MISSING_ITEMS = "missing_items"
    RESTORE_DEFINED_STATE = "restore_defined_state"


@dataclass(frozen=True, slots=True)
class RepairTarget:
    component: str
    item: str
    expected_version: str | None = None
    expected_checksum: str | None = None


@dataclass(frozen=True, slots=True)
class RepairPlan:
    scope: RepairScope
    targets: tuple[RepairTarget, ...]
    installation_type: str
    expected_commit_id: str | None


def plan_repair(
    context: InstallationContext,
    scope: RepairScope,
    targets: tuple[RepairTarget, ...],
) -> RepairPlan:
    """Create a repair plan without performing filesystem or package changes."""
    if not targets:
        raise ValueError("A repair plan must contain at least one target.")
    return RepairPlan(
        scope=scope,
        targets=targets,
        installation_type=context.installation_type,
        expected_commit_id=context.commit_id,
    )
