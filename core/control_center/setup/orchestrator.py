"""Top-level Python setup orchestration.

Identity is established before runtime state is written. Runtime preparation is
then delegated to the dedicated runtime manager. Existing native launchers are
kept as the temporary first-interpreter bridge during migration.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from core.control_center.runtime.manager import RuntimeManager
from core.control_center.runtime.preparation import RuntimePreparer, RuntimePreparationResult
from core.control_center.setup.identity import IdentitySetup, IdentitySetupResult


@dataclass(frozen=True)
class SetupResult:
    identity: IdentitySetupResult
    runtime: RuntimePreparationResult


class SetupOrchestrator:
    """Coordinate project identity and the pinned application runtime."""

    def __init__(
        self,
        project_root: Path | str,
        *,
        progress: Callable[[str], None] | None = None,
    ) -> None:
        self.project_root = Path(project_root).expanduser().resolve()
        self.progress = progress or (lambda _message: None)

    def run(self) -> SetupResult:
        identity = IdentitySetup(self.project_root).run()
        runtime = RuntimePreparer(
            RuntimeManager(self.project_root),
            progress=self.progress,
        ).prepare()
        return SetupResult(identity=identity, runtime=runtime)
