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

After setup and verification succeed, QuantVex removes these root-level bootstrap launchers from an installed package:

- `setup`
- `setup.cmd`
- `setup.ps1`

The permanent CLI under `application/control_center/` remains. The CLI and platform launchers preserve bootstrap files only when the local Git metadata contains the explicit `.git/quantvex-development` marker. This marker is local to the designated development workspace and is not committed or included in source archives; ordinary Git clones and ZIP installations therefore clean up after successful verification. If setup or verification fails, launchers remain available for recovery. Cleanup is restricted to these three known root-level files and never targets user data.

## 2. Permanent CLI launcher

The permanent Windows CLI launcher is:

```text
application\control_center\quantvex.cmd
```

The documented user-facing command name is `quantvex`. Where that command is available in the user's shell, use the commands below. The project launcher can also be invoked directly from the project root, for example:

```powershell
.\application\control_center\quantvex.cmd status
```

The permanent CLI remains after first-run setup launchers are removed.

## 3. Implemented CLI commands

| Command | Purpose | Implemented behavior |
|---|---|---|
| `quantvex` | Show help | Prints available command help. It does not start QV. |
| `quantvex setup` | Prepare QuantVex | Automatically detects `dev/`. Prepares the application environment and, when `dev/` exists, the isolated development environment/tools internally. Presents one unified setup flow; no developer-specific flag is required. |
| `quantvex status` | Inspect readiness | Uses the same environment readiness calculation and recovery message as `verify`, `test`, and `start`. Includes development requirements only when `dev/` exists. Normal output hides internal paths. |
| `quantvex verify` | Verify installation | Checks environment readiness first. If the application environment (and development environment/tools when `dev/` exists) is not ready, stops immediately and asks the user to run `quantvex setup`. Only after environment readiness passes does it check the bundled runtime, uv, CLI and prompt receivers. |
| `quantvex test` | Run development tests | Checks the same complete environment readiness gate first; if anything required is missing, displays the shared recovery message. Otherwise runs pytest using the isolated development environment against `dev/tests`. |
| `quantvex start` | Interact with the QuantVex Mind | Checks the same complete environment readiness gate first; if anything required is missing, displays the shared recovery message. Checks GitHub Releases for a newer official release and notifies without installing; then opens the interactive console connected to `quantvex_mind.quantvex.receive_prompt`. |
| `quantvex update` | Update from production release | Downloads the latest official GitHub Release, validates its manifest and file inventory, creates a verified backup under `data/backup/`, applies release-controlled files, and reconciles the exact Python/dependency/tool requirements. `data/` is excluded. |
| `quantvex update --main` | Update development checkout | Uses the GitHub `main` branch instead of an official release. Available only when `dev/` exists. Uses the same manifest, backup, protected-path and reconciliation workflow. |

### Current QV response limitation

The console and prompt-receiver connection are implemented and tested, but the current QuantVex receiver forwards the original prompt to the Intent Advisor, which responds with `I will guide you`. Model/provider connectivity, intelligent intent understanding, specialist delegation, and full agent reasoning are not yet implemented. Do not describe `quantvex start` as a fully intelligent AI assistant in release documentation until those capabilities exist and are verified.

## 4. CLI presentation and diagnostics

QuantVex uses a shared `application/control_center/cli_experience.py` presentation layer for consistent progress, success, warning, error and status messages. **CLI Output Golden Rule: Technically Smart. Naturally Human. Always Concise.** Keep messages short, simple and technically precise; use a natural, respectful voice with light emotion only where it fits. Make output understandable to developers and everyday users. Use `✓` success, `!` warning, `✗` error and `○` pending indicators.

- Default output is concise and user-facing; internal paths are hidden.
- Set `QUANTVEX_CLI_VERBOSE=1` to show additional diagnostic details. The communication tone remains unchanged.
- Errors are written to standard error and include a relevant next step when one is known.
- Progress percentages are not shown unless the operation can report a real measurable percentage.

## 5. Verification record

The following commands and behaviors have been exercised in the Windows Development/Testing workflow. The latest full suite result is **47 passed, 3 subtests passed**; Ruff lint, Ruff format check, and `git diff --check` pass:

| Command / check | Verification recorded |
|---|---|
| `quantvex setup` | Setup completed in a fresh Testing copy and prepared the project-managed environments. |
| `quantvex status` | Ran successfully in the fresh Testing copy. |
| `quantvex verify` | Passed in Development and in the fresh Testing copy. |
| `quantvex test` | Passed in Development and in the fresh Testing copy. The current Development suite result after removing deferred database code: **17 passed, 3 subtests passed**. |
| `quantvex start` | Interactive session tested: prompt accepted, QV returned `hi`, and `/exit` closed the session. |
| Bare `quantvex` | Help behavior is implemented; it does not start QV. |
| First-run launcher cleanup | Unit tests cover package cleanup even with ordinary Git metadata, preservation only with the explicit local development marker, and retention after failed verification. CLI and platform launchers share the same marker path. Fresh-ZIP end-to-end deletion remains a release-test item. |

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
- `quantvex verify`: passed; verified bundled runtime, uv, application components/environments, and development tools.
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
