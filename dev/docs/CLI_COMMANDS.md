# QuantVex CLI Command List

> Source of truth for CLI command planning and implementation status. Only product commands marked **Done** and explicitly scoped interaction prototypes marked **Prototype** may appear in help. Developer utilities are tracked separately and never become product commands.

## 1. General
- [x] `quantvex help` — **Done**
- [x] `quantvex version` — **Done**
- [x] `quantvex doctor` — **Done** (read-only Setup diagnostics; module-level aggregation)

## 2. Environment & Setup
- [x] `quantvex setup` — **Done** (environment preparation)
- [x] `quantvex reset_setup` — **Done** (hidden developer-only local setup reset command routed by the native launcher; not advertised in public help)
- [ ] `quantvex status` — Deferred; necessity and responsibilities are under discussion. Keep out of public help until a final decision is made.
- [ ] `quantvex repair` — Planned

## 3. Application
- [ ] `quantvex think` — Planned; add to help only when the interactive application runtime is implemented.
- [ ] `quantvex stop` — Planned
- [ ] `quantvex restart` — Planned

## 4. Updates
- [x] `quantvex update` - Interactive Stable/Main channel selection and read-only version check. Update installation is not yet implemented.
  - Stable: official approved GitHub Releases.
  - Main: exact GitHub main-branch commit comparison; developer installations only.
  - No channel flags or separate check flags.

## 5. Configuration
- [ ] `quantvex config` — Planned
- [ ] `quantvex config show` — Planned
- [ ] `quantvex config edit` — Planned
- [ ] `quantvex config reset` — Planned

## 6. Diagnostics & Logs
- [ ] `quantvex logs` — Planned
- [ ] `quantvex logs --latest` — Planned
- [ ] `quantvex logs --clear` — Planned
- [ ] `quantvex diagnostics` — Planned

## 7. Data & Backup
- [ ] `quantvex backup` — Planned
- [ ] `quantvex backup list` — Planned
- [ ] `quantvex restore` — Planned

## 8. Maintenance
- [ ] `quantvex clean` — Planned
- [ ] `quantvex clean --cache` — Planned
- [ ] `quantvex uninstall` — Planned

## 9. Development
- [ ] `quantvex dev` — Planned
- [ ] `quantvex dev test` — Planned
- [ ] `quantvex dev verify` — Planned
- [ ] `quantvex dev update` — Planned

---

## Current implementation snapshot

### Implemented and available
- [x] quantvex doctor
- [x] quantvex update (interactive Stable/Main selection and read-only version checks)
- [x] quantvex help
- [x] quantvex --help
- [x] quantvex -h
- [x] quantvex version
- [x] quantvex setup
- [x] Hidden developer reset command (`quantvex reset_setup`; omitted from public help)

### Update workflow status
- Stable version discovery: implemented.
- Main exact-commit discovery: implemented; developer checkout required.
- Download, backup, installation, verification, recovery, and active-channel persistence: not yet implemented.

### Deferred command
- `quantvex status` — Existing implementation is retained for now, but the command is not advertised in public help. Its necessity and responsibilities remain under discussion.

### Not yet implemented
- Stable/Main download-to-install orchestration, backup, installation, verification, recovery, and active-channel persistence.
- Main branch update download and installation workflow.
- quantvex think - reserved as the future command to launch the active Multi-Minds experience. The previous start command is not advertised because the interactive application runtime is not yet implemented.

## Planning and help-publication rule

1. Plan commands in this categorized inventory.
2. Implement the command and verify its actual behaviour.
3. Mark it **Done** when complete, or explicitly **Prototype** when only the interaction shell is available.
4. Only then add it to the help output in the Python CLI and both native launchers (Windows and POSIX).
5. Keep all three help outputs synchronized.

Planned commands must never appear in user-facing help. A prototype may appear only when its output clearly states its limited scope. A command is not **Done** merely because its name is accepted by an argument parser or launcher.
