# QuantVex CLI â€” Development Reference

**Purpose:** Keep a verified record of the command-line interface implemented and tested during development. Use this reference when preparing the end-user documentation for a release.

**Status:** Development reference â€” not release documentation. Update this file whenever a CLI command, launcher, or user-visible behavior changes. Record platform-specific verification separately; do not describe an untested platform as supported.

## 1. First-time setup launchers

Run the launcher from the QuantVex project directory. These are first-run bootstrap entry points, not the permanent CLI.

| Platform / shell | Command | Role |
|---|---|---|
| Windows Command Prompt | `setup` | Starts first-time setup through the Windows command launcher. |
| Windows PowerShell | `.\setup.ps1` | Explicitly runs the project PowerShell launcher. |
| Linux/macOS shell | `./setup` | Starts setup through the POSIX launcher. |

PowerShell can resolve `setup` to another command (for example, Pester). Use `.\setup.ps1` to explicitly select the project launcher.

### First-run cleanup behavior

On first-time setup, when no installation manifest existed before Setup began, QuantVex removes these root-level bootstrap launchers only after setup and verification succeed:

- `setup`
- `setup.cmd`
- `setup.ps1`

The three bootstrap launchers remain in the Development source project and are tracked in the repository. A fresh Developer or User download removes all three only after setup and verification succeed. The decision depends only on whether the installation manifest existed before Setup began; it does not depend on the dev/ directory, Git metadata, or a local marker. Existing installations retain their launchers, and failed setup retains them for recovery. The permanent CLI under `application/control_center/` remains.

## 2. Permanent CLI launcher

The permanent Windows CLI launcher is:

```text
application\control_center\quantvex.cmd
```

The documented user-facing command name is `quantvex`. Where that command is available in the user's shell, use the commands below. The project launcher can also be invoked directly from the project root, for example:

```powershell
.\application\control_center\quantvex.cmd status
```

The permanent CLI remains after first-run setup launchers are removed. The setup implementation is in `application/control_center/setup/`; `quantvex setup` remains a permanent CLI command and does not depend on the root bootstrap shortcuts.

## 3. Implemented CLI commands

| Command | Purpose | Implemented behavior |
|---|---|---|
| `quantvex` | Show help | Prints available command help. It does not start QV. |
| `quantvex setup` | Prepare QuantVex | Uses the persisted manifest profile when present; on first setup, detects a developer workspace from the project-root `dev/` directory. Prepares the application environment and, for `dev` installations, the isolated development environment/tools. Presents one unified setup flow; no developer-specific flag is required. |
| `quantvex status` | Inspect readiness | Uses installation-manifest profile to determine whether development requirements apply. Checks stable release availability without installing. |
| `quantvex doctor` | Diagnose installation | Runs common user diagnostics for every installation. For `dev` installations, also runs manifest-enabled source-quality and development-test checks. Replaces the public `verify` and `test` commands. |
| `quantvex start` | Interact with the QuantVex Mind | Checks environment readiness first, then opens the interactive console connected to `quantvex_mind.quantvex.receive_prompt`. |
| `quantvex update` | Update from production release | Available to user and developer installations. Downloads the latest official GitHub Release, validates its manifest and file inventory, creates a verified `pre_update_` backup under `data/backup/`, applies release-controlled files, reconciles dependencies, then updates the installation manifest. |
| `quantvex update --main` | Developer-only update | Available only when `data/registration/installation.json` declares installation type `dev`. Uses GitHub `main`; normal user installations receive an explicit restriction message. |

### Current QV response limitation

The console and prompt-receiver connection are implemented and tested, but the current QuantVex receiver forwards the original prompt to the Intent Advisor, which responds with `I will guide you`. Model/provider connectivity, intelligent intent understanding, specialist delegation, and full agent reasoning are not yet implemented. Do not describe `quantvex start` as a fully intelligent AI assistant in release documentation until those capabilities exist and are verified.

## 4. CLI presentation and diagnostics

QuantVex uses a shared `application/control_center/cli_experience.py` presentation layer for consistent progress, success, warning, error and status messages. **CLI Output Golden Rule: Technically Smart. Naturally Human. Always Concise.** Keep messages short, simple and technically precise; use a natural, respectful voice with light emotion only where it fits. Make output understandable to developers and everyday users. Use `✓` success, `!` warning, `✗` error and `○` pending indicators.

- Default output is concise and user-facing; internal paths are hidden.
- Set `QUANTVEX_CLI_VERBOSE=1` to show additional diagnostic details. The communication tone remains unchanged.
- Errors are written to standard error and include a relevant next step when one is known.
- Progress percentages are not shown unless the operation can report a real measurable percentage.

## 5. Verification record

The following commands and behaviors have been exercised in the Windows Development workflow. The latest full suite result is **65 passed, 8 subtests passed**; Ruff lint, compilation, and git diff checks pass:

| Command / check | Verification recorded |
|---|---|
| `quantvex setup` | Completed successfully on the current Development checkout; prepared application and development environments, verified readiness, and preserved developer launchers. |
| `quantvex status` | Ran successfully in the fresh Testing copy. |
| `quantvex doctor` | Passed on the current Development checkout; ran common diagnostics, Ruff source checks, and pytest using the developer profile in the installation manifest. |
| `quantvex start` | Interactive session tested: prompt accepted, QV returned `hi`, and `/exit` closed the session. |
| Bare `quantvex` | Help behavior is implemented; it does not start QV. |
| First-run launcher and relocation | Windows CMD/PowerShell route fresh source copies (including ZIP and Git-clone folder names) to the selected parent directory, preserve Git metadata, and remove root bootstraps only after successful Setup. Existing installations with a manifest run in place; failed Setup leaves a retry launcher in the relocated root. Isolated Windows fixtures cover ZIP/clone names, success/failure, and in-place behavior. Full real GitHub ZIP/clone release testing remains outstanding. |

**Platform scope:** The current bundled runtime is Windows. Linux/macOS launcher and runtime-layout handling exist in source, but matching bundled runtimes and platform-specific dependencies are not currently included and those platforms are not verified for setup completion.

## 6. Development checks (maintainer commands)

These are project-development checks, not end-user product commands. Run from the project root in the prepared Development checkout:

```powershell
# Lint (cache is configured under dev/tmp/)
.\dev\.venv\Scripts\python.exe -m ruff check --config dev\pyproject.toml application\control_center quantvex_mind dev\tests

# Formatting verification (same project-local cache)
.\dev\.venv\Scripts\python.exe -m ruff format --check --config dev\pyproject.toml application\control_center quantvex_mind dev\tests

# Full test suite (cache is configured under dev/tmp/)
.\dev\.venv\Scripts\python.exe -m pytest -q dev\tests

# Check patch whitespace
git diff --check
```

The CLI Experience implementation was verified on Windows on 2026-12-06:

- `quantvex status`: passed; displayed application and development readiness without exposing internal paths.
- `quantvex doctor`: passed on 2026-12-07 after Setup; common diagnostics, Ruff source checks, and the full development test suite all passed.
- Pytest: **23 passed, 3 subtests passed**.
- Ruff lint: passed for `application/control_center` and `dev/tests/test_cli.py`.
- Ruff format check: passed for `application/control_center` and `dev/tests/test_cli.py`.

The remaining import-order issue in `dev/tests/test_quantvex.py` was corrected with Ruff's import sorter. The complete scoped development checks now pass across `application/control_center`, `quantvex_mind`, and all `dev/tests`.

## 7. Release-documentation checklist

Before turning this reference into user documentation:

1. Verify the exact commands and launcher names in the release package.
2. Test first-time setup from a clean copy on every platform claimed as supported.
3. Confirm root bootstrap launchers disappear only after successful setup and remain after a failed setup.
4. Confirm the permanent CLI still works after bootstrap launcher cleanup.
5. Verify command output, exit behavior, and recovery guidance from a non-developer user's perspective.
6. Remove maintainer-only checks and internal implementation details from the end-user guide.
7. Clearly distinguish implemented behavior from planned or unavailable capabilities.

---

**Maintenance note:** This file is an internal development record. It is not a promise of release support, a stable public CLI contract, or a substitute for release-specific testing.
