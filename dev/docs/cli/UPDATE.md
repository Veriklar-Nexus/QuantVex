# QuantVex Update CLI

**Status:** The public Update CLI currently performs channel selection and read-only version/revision discovery only. Final Release discovery and Main commit comparison are implemented. Download managers exist as separate components but are deliberately bypassed by the CLI until the later update stages are approved. Backup, release installation, and post-update verification remain future stages.

## 1. Purpose and ownership

The Update CLI is a parent orchestration workflow. The **Update Orchestrator** owns sequencing, decisions, result handling, and transaction state. It delegates each stage to one dedicated child.

The update system must update only release-controlled QuantVex components. User-owned data must remain protected. Updates are manual; no automatic update behavior is introduced.

## 2. Five-child architecture

~~~text
quantvex update
└── Update Orchestrator
    ├── 1. Release Checker             [IMPLEMENTED]
    ├── 2. Download Manager            [IMPLEMENTED]
    ├── 3. Backup Manager              [PLACEHOLDER]
    ├── 4. Update Installer             [PLACEHOLDER]
    └── 5. Post-Update Verifier         [PLACEHOLDER]
~~~

| Child | Responsibility | Current status |
|---|---|---|
| 1. Release Checker | Discover the latest eligible official final Release, compare versions, and return uploaded asset metadata. | Implemented |
| 2. Download Manager | Select the current platform package, download it into project-local temporary storage, and verify its digest, archive structure, and package manifest. | Implemented component; bypassed by current CLI |
| 3. Backup Manager | Create and verify a pre-update backup under data/backup/. | Placeholder |
| 4. Update Installer | Apply only the release-controlled files authorized by the update manifest. | Placeholder |
| 5. Post-Update Verifier | Verify the installed release and application readiness after installation. | Placeholder |

The Backup Manager is Child 3. It is not the parent orchestrator. The orchestrator invokes it after a release has been found and downloaded, and before the installer is allowed to change installed files.

## 3. Command surface and current implementation

| Command | Behavior | Status |
|---|---|---|
| quantvex update | Prompt for Release or Main on every invocation, clear the menu, then run the selected channel check. | Implemented |

The only public update command is `quantvex update`. It always presents the Release/Main channel menu. There are no `--check`, `--release`, or `--main` flags. Selecting a channel expresses the user's update intent; the CLI then identifies the installed version/revision and checks the corresponding official source for the latest version/revision. Release checks the latest official final Release (drafts and prereleases are excluded). Main compares the installed Git HEAD with the exact SHA returned by GitHub's main-branch commit API and reports local modifications; Main is available only when dev/ exists. If a newer version is found, the CLI presents a second prompt showing that version and allows the user to select it or press Esc. Selecting it does not download or install yet; those stages remain disabled. No channel is persisted.

## 4. Interactive command behavior

The terminal selection is intentionally simple and works through the native Windows and POSIX launchers:

~~~text
$ quantvex update
Choose an update channel:
  1. Release  - Official published releases
  2. Main     - Latest commit (Recommended for developers only)
  Press Esc to Exit
Select channel [1/2]: 1

[The temporary menu is cleared in an interactive terminal.]
New Update Available.
Would you like to update?
  1) Update to 1.y.y
     Press Esc to Exit
Choose option: 1

Update installation is not available in this stage. Nothing was changed.

Main selection presents the latest Main revision and offers the same version-selection
prompt. Selecting a version does not start download or installation.
~~~

Rules:
- Every `quantvex update` invocation prompts for Release, Main, or Cancel.
- No command-line channel selectors or separate check flags are supported.
- Main is rejected unless the project contains dev/.
- Main requires a Git checkout. It reads Git metadata only; it never fetches, pulls, checks out, or resets files.
- If the Main SHA differs, the CLI reports the installed and remote commit IDs, latest commit message, and commit URL. Local modifications are separately reported; no update stage is started.
- No active channel is persisted by the current check-only workflow. Channel persistence belongs after a future update has installed and passed verification.

## 5. Child 1 - Release Checker

Entry points:
- Windows: core/launcher/windows/quantvex.ps1
- POSIX: core/launcher/posix/quantvex
- Python CLI: core/control_center/core/cli/main.py

Call order for the Release selection:

1. Native launcher recognizes `quantvex update` and starts the project-local Python CLI.
2. The CLI displays the temporary Release/Main/Cancel menu.
3. After Release is selected, the menu is cleared.
4. Python CLI loads the installed version from core/control_center/app/version.json.
5. core/control_center/update/release_checker.py::check_latest_release() requests the official GitHub latest-release endpoint:
   https://api.github.com/repos/Veriklar-Nexus/QuantVex/releases/latest
6. Child 1 validates the release response, release eligibility, tag format, version, official release URL, and uploaded asset metadata.
7. Child 1 compares the latest final Release version with the installed version using semantic-version precedence.
8. The result returns to the CLI, which reports the installed and latest versions and stops. Child 2 and later update stages are not invoked.

### Release selection policy

- The source is the official Veriklar-Nexus/QuantVex GitHub repository.
- The GitHub releases/latest endpoint is used; draft and prerelease releases are excluded.
- The returned record is independently checked to ensure it is not marked draft or prerelease and its tag is a final Release semantic version.
- Uploaded asset names, official browser download URLs, sizes, and GitHub-provided digests are returned to the next child.
- A GitHub 404 means no published final Release is currently available.
- Network, rate-limit, malformed-response, invalid-tag, or unexpected-source errors are reported as check failures.
- The check does not download assets, create directories, create backups, write update state, or modify installed files.

### Result behavior

- Installed version is current: ✓ QuantVex is already up to date.
- No published final Release: No approved final QuantVex Release is available yet.
- Newer final Release found: show installed version, latest version, and official release details. Clearly state that installation is not implemented yet.
- Readiness or source failure: report the failure and exit non-zero.

## 6. Main channel - Commit Checker

The Main channel is for developer installations only. It checks the official repository's current `main` commit using:

`https://api.github.com/repos/Veriklar-Nexus/QuantVex/commits/main`

The checker:
1. Reads the installed checkout's exact commit using read-only `git rev-parse HEAD`.
2. Reads the working-tree status using read-only `git status --porcelain`.
3. Requests the official Main commit metadata from GitHub.
4. Validates the 40-character commit SHA, official GitHub commit URL, and commit metadata.
5. Compares the installed SHA with the remote Main SHA and reports whether they match.
6. Warns if local modifications or untracked files exist. It never changes or discards them.

If the local checkout is not a Git repository, Main checking stops with a clear error rather than guessing the installed revision. This check does not fetch Git objects or determine ancestry; a different SHA means the remote and installed revisions differ, not necessarily that the remote is ahead.

## 7. Child 2 - Download Manager

### Release asset naming contract

A release publishes one package per supported OS/architecture, using the exact asset name:

- Windows: QuantVex-<version>-windows-x86_64.zip
- Windows ARM64: QuantVex-<version>-windows-arm64.zip
- Linux: QuantVex-<version>-linux-x86_64.tar.gz
- Linux ARM64: QuantVex-<version>-linux-arm64.tar.gz
- macOS: QuantVex-<version>-macos-x86_64.tar.gz
- macOS ARM64: QuantVex-<version>-macos-arm64.tar.gz

The version segment is the final Release version without the leading v. Child 2 selects exactly one asset matching the current platform. It does not guess, download every asset, or fall back to GitHub's automatically generated source archives. This is the required contract for future QuantVex release publishing; the repository currently has no published final Release package asset, so a live package download cannot yet be exercised.

### Call order and behavior

1. Parent passes Child 1's ReleaseCheckResult and the project root to orchestrator.py::download_selected_release().
2. download_manager.py::download_release() determines the current platform unless the parent explicitly supplies a platform key.
3. Child 2 selects the exact expected asset name and requires the asset to be marked uploaded.
4. Child 2 requires GitHub's release asset sha256:<64-hex> digest and a valid declared size.
5. Child 2 validates the official GitHub release download URL.
6. Child 2 creates a unique staging directory under essentials/runtime/temp/update/.
7. Child 2 streams the package into that directory, enforcing the declared size and maximum download size.
8. Child 2 checks the final HTTPS redirect host, downloaded byte count, and SHA-256 digest.
9. Child 2 inspects the archive without extracting it. It rejects traversal/absolute paths, links, special files, duplicate or case-colliding paths, excessive entry counts, and missing root-level update_manifest.json.
10. Child 2 validates the package manifest and confirms that its file inventory exactly matches the archive's files and declared sizes.
11. On success, Child 2 returns a DownloadedRelease containing the staged package path, digest, size, platform, and validated manifest. The staging directory remains available for Child 3.
12. On failure, Child 2 removes only the unique staging directory it created and returns an error. It does not touch the installed application or user data.

### Project-local staging and limits

- Staging root: essentials/runtime/temp/update/.
- Downloaded files never use the system temporary directory.
- Maximum compressed package size: 8 GiB.
- Maximum declared expanded file inventory: 16 GiB.
- Maximum archive entries: 200,000.
- Maximum update_manifest.json size: 1 MiB.
- Windows packages use ZIP; Linux and macOS packages use gzip-compressed TAR.
- Child 2 does not extract or install the package.

### Package manifest contract

Every release archive must contain exactly one root-level update_manifest.json. Its minimum structure is:

~~~json
{
  "schema_version": 1,
  "product": "QuantVex",
  "version": "0.0.2",
  "platform": "windows-x86_64",
  "files": [
    {
      "path": "core/control_center/app/version.json",
      "size": 123,
      "sha256": "<64 hexadecimal characters>"
    }
  ]
}
~~~

Rules enforced by Child 2:

- Product, version, and platform must match the selected release package.
- files must be a non-empty list of unique, case-insensitive-safe relative paths.
- Every file entry must declare a non-negative size and a 64-character SHA-256 value.
- core/control_center/app/version.json must be listed, readable, and identify the same QuantVex product version as the selected release.
- Every listed file must exist in the archive with the declared size.
- Every regular file in the archive, other than update_manifest.json, must be listed.
- Reject paths that target data/, .git/, dev/, environment state, temporary files, XDG state, or package caches.
- Reject path traversal, absolute paths, symlinks, hard links, devices, FIFOs, and case-colliding paths.

Child 2 validates the per-file hash format and package inventory. Child 4 must verify each listed file's actual SHA-256 again before installing it.

### Integrity boundary

Child 2 verifies that the downloaded bytes match the SHA-256 digest supplied by GitHub's release asset metadata. This is a package-integrity check against GitHub's reported digest; it is **not** an independent publisher signature or a complete authenticity/trust-root system. A signed release/trust-root design remains required before claiming independent release authenticity.

## 7. Current module layout

~~~text
core/control_center/update/
├── __init__.py
├── orchestrator.py
├── release_checker.py
├── download_manager.py
├── backup_manager.py
├── update_installer.py
└── post_update_verifier.py
~~~

- orchestrator.py: parent controller; Child 1 check dispatch and Child 2 download dispatch.
- release_checker.py: implemented Child 1.
- download_manager.py: implemented Child 2.
- backup_manager.py: Child 3 placeholder.
- update_installer.py: Child 4 placeholder.
- post_update_verifier.py: Child 5 placeholder.

The three remaining placeholder children raise NotImplementedError if invoked. The full-update orchestrator is explicitly unavailable until the remaining stages and recovery workflow are implemented.

## 8. Planned full-update sequence

When the remaining children are implemented, the parent workflow will run them in this order:

1. **Release Checker:** identify an eligible release and target version.
2. **Download Manager:** download and verify the selected platform package in project-local temporary storage.
3. **Backup Manager:** create a unique backup in data/backup/, inventory and hash its contents, and verify that it can be read. If backup creation or verification fails, stop before installation.
4. **Update Installer:** apply only explicitly allowlisted release-controlled paths. Do not overwrite the project root wholesale.
5. **Post-Update Verifier:** verify installed files, release identity, runtime/dependency consistency, and applicable readiness checks.

The orchestrator records the final outcome. If installation or post-update verification fails, the orchestrator must coordinate recovery from the verified backup before reporting failure. Recovery must never overwrite or delete user-owned data.

### Stage and batch boundaries

Stages are sequential gates: the next stage may begin only after the previous stage has completed and its result has passed validation. A stage may process its workload in multiple bounded batches; a batch is not a separate update transaction.

- **Download stage:** stream the selected package in bounded byte chunks, verify the completed package, and do not extract it into the installation.
- **Backup stage:** inventory and copy release-controlled files in bounded file batches, recording each file's size and SHA-256. Do not proceed until the complete backup is verified.
- **Install stage:** apply only manifest-authorized files in bounded batches. Record progress after each batch so interruption can be recovered safely.
- **Verification stage:** verify installed files and runtime/readiness checks in bounded groups. Finalize only after every required check passes.

Each batch must be deterministic, auditable, and safe to retry. A failed batch stops the stage; it must not silently skip files or proceed to the next stage. The current CLI stops before the Download stage, so none of these update-processing batches run yet.

## 9. Update ownership boundaries

### Release-controlled content

The final update manifest will define the exact files and directories that a release may replace. The intended scope includes application source, CLI and launchers, UI, agents/modules, pinned runtime, dependencies, required tools, application templates/defaults, and bundled assets.

The manifest must be an explicit allowlist. Do not infer ownership by copying broad folders or extracting an archive over the project root.

### Protected content

At minimum, preserve:
- data/ including registration, settings, credentials, profiles, databases, agent memory, generated outputs, backups, and update history.
- .git/ and local development state.
- dev/ and developer-owned tests/tools.
- essentials/runtime/state/, temporary/cache/XDG state, and other project-local generated state.
- Any other user-created or locally managed content.

Data migrations must be separate, versioned, and non-destructive. Binary rollback must not roll back user-data migrations.

## 10. Safety requirements for remaining children

- Backup must cover every release-controlled file the transaction may replace and include an inventory plus SHA-256 hashes.
- No installed release-controlled file may change before backup verification succeeds.
- Apply must be recoverable and record durable transaction progress.
- Child 4 must revalidate the manifest and each file hash immediately before installation.
- Post-update verification must pass before the new release is recorded as installed.
- Failed apply or verification must trigger recovery from the verified backup.
- Interrupted transaction recovery must be idempotent and protect user data.
- Do not use Git reset, clean, checkout, or force operations as an update mechanism.
- No automatic updates.

## 11. Implementation progress

Implement and test one child at a time, updating this document as each child becomes functional:

1. Release Checker — completed for read-only final Release discovery.
2. Download Manager — completed for platform asset selection, project-local download, GitHub digest verification, archive safety, and manifest inventory validation.
3. Backup Manager — next; create and verify the pre-update backup in data/backup/.
4. Update Installer — safely apply manifest-authorized release files.
5. Post-Update Verifier — verify the completed installation.
6. Complete parent orchestration, recovery, transaction state, and end-to-end Windows/POSIX tests.

Do not mark a child complete or advertise a full update command until its behavior and failure cases have been tested.
