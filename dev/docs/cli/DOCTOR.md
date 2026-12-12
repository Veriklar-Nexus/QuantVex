# QuantVex Doctor CLI

**Status:** Implemented for the current Setup diagnostic responsibility.
**Scope:** Read-only pre-Setup prerequisite checks and post-Setup environment diagnostics.

## 1. Purpose and ownership

Doctor is QuantVex's read-only diagnostic entry point. It identifies problems that can prevent Setup or the prepared QuantVex environment from working, then gives the user an actionable next step.

Doctor diagnoses only. It does not install, modify, reset, synchronize, or repair the project.

## 2. Diagnostic architecture

Doctor reports health at the application-module responsibility level, not at the level of individual files, packages, or validators.

At the current development stage, Setup is the only established post-Setup diagnostic category. Runtime, virtual environment, pinned tools, dependencies, project registration, host identification, and environment verification all aggregate into the single Setup result. As additional application modules are introduced, each module can register its own diagnostic category and read-only checks.

Internal validators remain implementation details. They must not appear as a successful checklist in ordinary Doctor output.

## 3. Entry points and platform routing

- Windows native entry: `application/launcher/windows/quantvex.ps1`
- POSIX native entry: `application/launcher/posix/quantvex`
- Shared post-Setup diagnostics: `application/control_center/core/cli/main.py::show_doctor()`
- Shared reusable validation: `application/control_center/validation/validators.py`

The native launcher selects the diagnostic path using the environment-state record as the Setup-completion boundary:

1. If the environment-state record does not exist, run only native pre-Setup validators required for Setup to execute. Do not treat missing registration, host-identification, Python, uv, virtual environment, or state records as errors; Setup creates those records and components.
2. If the environment-state record exists and the project Python runtime is usable, delegate to the Python Doctor implementation. Missing or invalid registration and host-identification records are post-Setup failures, not reasons to fall back to pre-Setup mode.
3. If the environment-state record exists but the project Python runtime is unavailable, report that failure under the post-Setup Setup category. Never run pre-Setup checks in this state.

## 4. Pre-Setup behavior

Before Setup, missing registration, saved host identification, Python runtime, uv, virtual environment, and environment-state records are expected. They are not reported as errors because Setup creates them.

The native pre-Setup Doctor checks only prerequisites that Setup itself needs:

- Required Setup orchestrators and platform-specific system-detection / registration modules.
- Shared system and environment validation modules.
- Environment bootstrap entry point.
- Product version metadata.
- Pinned bootstrap manifest and required platform-specific uv metadata.
- Non-empty application dependency lockfile.
- Required native commands and SHA-256 utility.
- Supported operating system and architecture.

If those prerequisites pass, the exact user-facing guidance is:

```text
Doctor didn't find any errors so far.
What you can do: Run 'quantvex setup' to get it ready.
```

If prerequisites fail, show only the failed prerequisite details (never a Setup category heading or successful validator list), followed by guidance to correct them and run Setup.

## 5. Post-Setup behavior

The Python Doctor runs all currently registered read-only checks; one failure must not prevent other safe checks from running:

1. Inspect the pinned environment manifest.
2. Validate project registration and confirm that its saved location matches the current project root.
3. Validate saved system identification against the current OS, architecture, platform, and execution environment.
4. Check the project virtual-environment Python, project-local uv, and dependency lockfile.
5. Validate the saved environment verification record against the project, platform, versions, and lockfile identity.
6. Probe the project Python and uv versions without changing the installation.
7. Validate installed package pins and run `uv pip check` without synchronizing packages.
8. Aggregate all failed checks under the current Setup category. Additional diagnostic categories will be added when their owning application modules are introduced.

All checks are read-only. The subprocess environment is created with `create_directories=False`; Doctor must not create or repair runtime, cache, temporary, or configuration directories.

## 6. User-facing output contract

Healthy pre-Setup:

```text
Doctor didn't find any errors so far.
What you can do: Run 'quantvex setup' to get it ready.
```

Healthy post-Setup:

```text
✓ Setup

All good! No issues found.
```

Failed Setup:

```text
✗ Setup
  - The project Python environment is missing or does not match its pinned version.

What you can do: Run 'quantvex setup' to repair the project environment.
```

Rules:
- Before Setup, show only failed prerequisite details; do not display a category heading.
- After Setup, show each registered diagnostic category and details for failures only. Currently Setup is the only registered category.
- Collapse duplicate or cascading low-level failures into one understandable issue.
- Never print successful validator names, internal file paths, or a decorative Doctor heading.
- Use the corrective command only when it exists. At this stage, `quantvex setup` is the supported preparation/recovery command; `quantvex repair` remains planned.
- Return exit code 0 when all applicable checks pass; return a non-zero exit code when a Setup issue is found.

## 7. Failure handling

- Before Setup, a failed prerequisite is reported by itself with guidance to run Setup after correcting it.
- After Setup, missing or invalid registration, host identity, runtime, uv, lockfile, state record, or package pins are reported under the Setup category.
- Post-Setup validation continues across all safe checks even when registration or host identity fails.
- A failure in one validator must not prevent the remaining applicable post-Setup checks from reporting their results, unless a prerequisite makes those checks unsafe or impossible.
- Unexpected exceptions are handled by the CLI boundary and written to the project-local diagnostic log; Doctor itself does not repair the failure.

## 8. Growth as QuantVex develops

When a distinct application module is introduced:

1. Define the diagnostic responsibility owned by that module.
2. Implement its read-only diagnostic provider and validators.
3. Decide whether it merits a top-level Doctor result.
4. Document its failure details, severity, and supported recovery action.
5. Keep the Windows and POSIX native pre-Setup behavior consistent.

Do not add separate user-facing categories for validators or subcomponents that belong to Setup.

## 9. Verification and completion criteria

Doctor's current Setup responsibility is considered implemented when the following remain passing:

- Pre-Setup checks ignore records and components that Setup itself creates.
- Missing Setup prerequisites are reported without a category heading or successful-check noise.
- A healthy pre-Setup project receives the exact Setup guidance above.
- A healthy post-Setup project prints only the two-line Setup success result.
- Failed post-Setup checks are aggregated, with no successful validator noise.
- Registration and host-identification failures return cleanly without secondary exceptions.
- Doctor does not create directories, change files, download, install, or repair.
- Windows PowerShell parsing and native execution pass.
- POSIX shell syntax and native execution pass on a supported Linux/macOS environment.
- Tests cover healthy, failed, pre-Setup, post-Setup, and read-only behavior.

Update this document whenever the diagnostic responsibilities, call order, output contract, or recovery guidance changes.
