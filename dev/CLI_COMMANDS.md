# QuantVex CLI â€” Development Reference

**Purpose:** Keep a verified record of the command-line interface implemented and tested during development. Use this reference when preparing the end-user documentation for a release.

**Status:** Development reference â€” not release documentation. Update this file whenever a CLI command, launcher, or user-visible behavior changes. Record platform-specific verification separately; do not describe an untested platform as supported.

## 1. First-time setup bootstrap

QuantVex has exactly **one root-level bootstrap file**: `setup.cmd`. It is a hybrid script with a native Windows CMD section and a POSIX shell section. The `.cmd` suffix is only the filename; it does not prevent POSIX shells from reading the same file.

| Platform / shell | Command |
|---|---|
| Windows Command Prompt | `setup.cmd` |
| Windows PowerShell | `./setup.cmd` |
| Linux/macOS terminal | `sh ./setup.cmd` |

On Windows, CMD executes the Windows section. On Linux/macOS, explicitly pass the same file to `sh` to execute its POSIX section; it is not a native double-click launcher on those systems. The POSIX bootstrap requires Python 3.13 or newer. The bundled runtime and application dependencies currently target Windows, so complete native Linux/macOS installation is not yet supported or verified.

### First-run cleanup and recovery

A fresh ZIP download or Git clone runs setup inside its existing project directory. The bootstrap never moves project files, hidden `.git` metadata, or sibling folders into the parent directory. After successful first-time setup, it removes only its own `setup.cmd` file. If setup fails, the bootstrap remains in the same project directory for retry. Existing installations with an installation manifest run setup in place and retain the bootstrap.

The permanent CLI under `application/control_center/` remains after bootstrap cleanup.

## 2. Permanent CLI launchers

The permanent Windows launchers are:

- Root shim: `quantvex.cmd`
- Internal launcher: `application\control_center\quantvex.cmd`
- CLI implementation: `application/control_center/cli.py`

The root shim forwards all arguments to the internal launcher. From the project root, Windows Command Prompt can run `quantvex status` directly. PowerShell does not search the current directory for bare commands, so use `.\quantvex.cmd status` there. The internal launcher can also be invoked directly when needed.

The permanent CLI launchers remain after the one-time bootstrap is removed. The setup implementation is in `application/control_center/setup/`; `quantvex setup` remains a permanent CLI command and does not depend on the root bootstrap file.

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

The following commands and behaviors have been exercised in the Windows Development workflow. The latest full suite result is **66 passed, 3 subtests passed**; Ruff lint, compilation, and git diff checks pass:

| Command / check | Verification recorded |
|---|---|
| `quantvex setup` | Completed successfully on the current Development checkout; prepared application and development environments, verified readiness, and preserved developer launchers. |
| `quantvex status` | Ran successfully in the fresh Testing copy. |
| `quantvex doctor` | Passed on the current Development checkout; ran common diagnostics, Ruff source checks, and pytest using the developer profile in the installation manifest. |
| `quantvex start` | Interactive session tested: prompt accepted, QV returned `hi`, and `/exit` closed the session. |
| Bare `quantvex` | Help behavior is implemented; it does not start QV. |
| First-run bootstrap in-place setup | The single hybrid `setup.cmd` runs fresh ZIP and Git-clone projects in place without moving project contents or touching sibling directories. It removes only itself after successful first-time setup; failed setup retains it for retry. Windows CMD fixtures verify that both `QuantVex` and `QuantVex-main` folder names remain intact, `.git` stays in the project, sibling folders remain untouched, and existing installations retain the bootstrap. Native Linux/macOS setup completion and real GitHub ZIP testing remain outstanding. |

**Platform scope:** The current bundled Python runtime and dependencies target Windows. The single bootstrap also supports a POSIX shell handoff when Python 3.13 or newer is available, but Linux/macOS bundled runtimes, dependencies, and native setup completion are not yet verified.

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
3. Confirm the single root bootstrap disappears only after successful setup and remains after a failed setup.
4. Confirm the permanent CLI still works after bootstrap cleanup.
5. Verify command output, exit behavior, and recovery guidance from a non-developer user's perspective.
6. Remove maintainer-only checks and internal implementation details from the end-user guide.
7. Clearly distinguish implemented behavior from planned or unavailable capabilities.

---

**Maintenance note:** This file is an internal development record. It is not a promise of release support, a stable public CLI contract, or a substitute for release-specific testing.
