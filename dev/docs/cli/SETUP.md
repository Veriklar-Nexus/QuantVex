# QuantVex Setup CLI — Orchestration Design

**Status:** Current-flow reference; update alongside implementation.
**Scope:** The orchestration behind `quantvex setup` on Windows and POSIX.

## 1. Purpose and ownership

`quantvex setup` is an orchestration-level command. It coordinates host identification, project registration, managed runtime preparation, virtual-environment creation or validation, dependency synchronization, and final environment verification.

The launcher coordinates the stages. The system Setup orchestrator owns host identification and project registration. The environment bootstrap owns the managed runtime and Python environment. Read-only validators report facts; orchestration code decides whether to reuse, create, rebuild, or fail.

Setup may create or update project-managed setup artifacts. It must not overwrite user-owned data.

## 2. High-level call flow

The current launcher flow is:

```text
quantvex setup
    |
    v
Native launcher (Windows / POSIX)
    |
    v
System Setup orchestrator
    |-- Identify current OS, architecture, OS version, execution environment
    |-- Validate saved system identification
    |-- If invalid/missing: run system detection and save result
    |-- Register project at its current location
    |-- Validate saved project registration
    |
    v
Environment bootstrap
    |-- Load pinned bootstrap manifest
    |-- Validate project registration and system identification
    |-- Select platform-specific pinned uv artifact
    |-- Prepare project-local paths and environment variables
    |-- Acquire / validate uv
    |-- Find / install / validate managed Python
    |-- Validate dependency lockfile
    |-- Validate existing environment identity and virtual environment
    |-- Create or reuse virtual environment
    |-- Validate virtual environment
    |-- Dry-run dependency synchronization
    |-- Synchronize dependencies only when required
    |-- Write environment verification state
    |
    v
Python CLI setup verification
    |-- Run read-only session/environment readiness checks
    |-- Confirm Setup completion or report failure
```

The order is intentional: system identity and project registration are established before the environment bootstrap relies on them.

## 3. Stage A — Native launcher

**Entry points**
- Windows: `application/launcher/windows/quantvex.ps1`
- POSIX: `application/launcher/posix/quantvex`

Responsibilities:
1. Resolve the project root relative to the launcher, not the current working directory.
2. Validate the requested command.
3. For `setup`, invoke the native system Setup orchestrator.
4. Stop immediately if that stage fails.
5. Invoke the environment bootstrap only after system Setup succeeds.
6. Stop immediately if bootstrap fails.
7. Confirm that the project Python and Python CLI entry point exist.
8. Invoke the Python CLI's `setup` completion verification.

Windows has an additional consecutive-Setup fast path: when the project Python and CLI exist, it calls `main.py --check-awake`. A successful read-only readiness check exits without rerunning the preparation stages. If that check fails, Windows falls through to Setup recovery.

The POSIX launcher currently runs its Setup stages directly and does not have the same `--check-awake` shortcut. Keep platform behavior aligned when this flow is next revised.

## 4. Stage B — System identification and project registration

**Implementation**
- Windows: `application/control_center/system/setup/setup.ps1`
- POSIX: `application/control_center/system/setup/setup.sh`
- Shared read-only validators:
  - `application/control_center/system/validation/validators.psm1`
  - `application/control_center/system/validation/validators.sh`

Call order:

1. Resolve the project root and registration data directory.
2. Load the system validation functions.
3. Identify the current host properties:
   - OS family
   - CPU architecture
   - OS version
   - Execution environment (including WSL detection where applicable)
4. Call `Test-QVSystemInfo` (PowerShell) or `qv_validate_system_info` (POSIX) against `data/registration/system_info.json`.
5. If saved identification is valid for this host, reuse it.
6. Otherwise load and run the platform's system detection module:
   - Windows: `system_detection/system_detection.psm1`, function `Get-QVSystemInfo`
   - POSIX: `system_detection/system_detection.sh`, function `qv_detect_system`
7. Validate the detection result and atomically save `data/registration/system_info.json`.
8. Load the project registration module:
   - Windows: `project_detection/project_registration.psm1`, function `Register-QVProject`
   - POSIX: `project_detection/project_registration.sh`, function `qv_register_project`
9. Register the current project root in `data/registration/registration.json`.
10. Perform read-only registration validation using `Test-QVProjectRegistration` or `qv_validate_project_registration`.
11. Return success to the launcher only after both system identification and project registration are valid.

The validators do not create or repair records. The Setup orchestrator owns those actions.

## 5. Stage C — Managed runtime and environment bootstrap

**Implementation**
- Windows: `application/environment/bootstrap.ps1`
- POSIX: `application/environment/bootstrap.sh`
- Environment validators:
  - `application/environment/validation/validators.psm1`
  - `application/environment/validation/validators.sh`
- Shared system validators are also loaded where needed.

Current logical order:

### 5.1 Load and validate setup inputs
1. Load environment and system validation functions.
2. Read `application/environment/manifests/bootstrap_manifest.json`.
3. Read and validate project registration.
4. Read saved system identification.
5. Validate that the saved host identity matches the current host.
6. Resolve the platform key and select the pinned uv metadata.
7. Resolve the dependency lockfile from the manifest.

### 5.2 Prepare project-local storage
Create/use managed paths under `application/environment/` for:
- uv tools
- managed Python runtime
- downloads
- caches
- temporary files
- virtual environment
- environment verification state
- XDG configuration/data

Set uv, XDG, and temporary-directory environment variables so setup activity stays inside the project environment.

### 5.3 Prepare uv
1. Call `Test-QVExecutableVersion` or `qv_test_uv_version`.
2. If the pinned uv executable is already valid, reuse it.
3. Otherwise validate any cached archive against the manifest SHA-256.
4. Download the pinned archive if needed.
5. Verify the downloaded archive checksum.
6. Extract to a temporary staging directory.
7. Locate and stage the expected executable.
8. Validate the staged uv version.
9. Replace an invalid/missing project-local uv with the verified executable.

### 5.4 Prepare managed Python
1. Ask uv to find the pinned Python version.
2. Validate the candidate with `Test-QVPythonRuntime` or `qv_test_python_runtime`.
3. If no valid managed runtime is available, install the pinned version using uv.
4. Find the installed runtime again and validate its version.
5. Continue only with a validated managed Python executable.

### 5.5 Prepare the virtual environment
1. Confirm the dependency lockfile exists.
2. Validate the saved environment identity with `Test-QVEnvironmentStateIdentity` or `qv_test_environment_state_identity`.
3. Validate the existing venv with `Test-QVVirtualEnvironment` or `qv_test_virtual_environment`.
4. Honor the explicit force-rebuild flag when set.
5. If invalid, remove only the verified project-local `.venv` path and create a new venv using the managed Python runtime.
6. Validate the resulting virtual environment again.

### 5.6 Synchronize dependencies
1. Run `Get-QVDependencySyncPlan` (PowerShell) or `qv_dependencies_need_sync` (POSIX) as a dry run against the pinned lockfile.
2. If already synchronized, do not reinstall packages.
3. If changes are required, run `uv pip sync` against the project venv and lockfile.
4. Treat dry-run or sync errors as Setup failures.

### 5.7 Persist verification state
After successful runtime and dependency preparation, write `application/environment/state/environment.json` with project identity, project root, platform, product/runtime versions, lockfile identity and verification timestamp. Write through a temporary file and replace the state file.

## 6. Stage D — Final Python CLI verification

**Implementation:** `application/control_center/core/cli/main.py`

The native launcher invokes the Python CLI's `setup` command after bootstrap. `run_setup()` calls `check_session_environment()`, which performs read-only validation before reporting Setup completion.

The readiness gate currently validates, in broad terms:
1. Project registration.
2. Pinned environment manifest and product version metadata.
3. Saved system identification against the current host.
4. Dependency lockfile and pinned package requirements.
5. Project-local uv presence and pinned version.
6. Environment verification state against current project, platform, product version, manifest pins, and lockfile metadata.
7. Active Python interpreter / venv identity and managed Python base path.
8. Installed dependency consistency through `uv pip check`.

The Python validator functions live in `application/control_center/validation/validators.py`. They are read-only and return validation results; callers own decisions and user-facing messages.

## 7. Validator ownership and call discipline

| Validator area | Responsibility | Called by |
|---|---|---|
| System validation | Saved system identity and project registration | System Setup, bootstrap, Doctor/readiness callers |
| Environment validation | uv, Python, venv, environment state, dependency sync planning | Environment bootstrap and diagnostic callers |
| Python control-center validation | JSON, registration, system info, manifest, locked packages, environment state | Python CLI readiness and diagnostic callers |

Rules:
- Validators must remain read-only and reusable.
- A validator reports facts and a useful reason; it must not decide which command to run.
- Orchestrators own ordering, branching, creation, replacement, synchronization, and failure handling.
- Avoid duplicate validation when a prior result is still authoritative for the same inputs and stage.
- Revalidate after a mutating operation (for example, after creating the venv).
- Persist environment verification state only after all required preparation succeeds.
- Keep detailed technical errors in project-local logs where appropriate; keep ordinary CLI output concise.

## 8. Failure handling

- Stop the pipeline when a required stage fails; do not run later stages against incomplete prerequisites.
- Preserve a clear stage/component identity in diagnostic logs.
- Do not claim Setup succeeded until the final readiness gate passes.
- Never treat missing setup-generated records as pre-Setup failures in Doctor's preflight mode.
- Recovery behavior must be explicit and bounded to project-managed paths.
- Never delete or overwrite user-owned data as part of Setup recovery.

## 9. Future alignment and release checklist

As Setup evolves, update this document whenever a function, validator, stage, or call order changes.

Before release, verify:
- Windows and POSIX have equivalent lifecycle semantics.
- Consecutive Setup behavior is consistent across platforms.
- Relocation and OS/architecture changes trigger the correct re-identification and registration path.
- Valid pinned runtime/tool artifacts are reused; invalid artifacts are safely replaced.
- Virtual environment reuse/rebuild decisions are correct.
- Dependencies are synchronized only when needed and always from the pinned lockfile.
- State is written only after successful preparation.
- Failure paths stop safely and produce actionable diagnostics.
- Setup tests cover each stage and the transitions between stages.
