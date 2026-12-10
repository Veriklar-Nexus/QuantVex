# QuantVex CLI Command List

> Source of truth for CLI command planning and implementation status. Only commands marked **Done** are eligible for the user-facing `quantvex help` output. Add a command to help when its implementation is complete and verified.

## 1. General
- [x] `quantvex help` — **Done**
- [x] `quantvex version` — **Done**
- [ ] `quantvex doctor` — Planned

## 2. Environment & Setup
- [x] `quantvex awaken` — **Done** (environment preparation)
- [x] `quantvex reset_setup` — **Done** (internal maintenance command; intentionally omitted from public help)
- [x] `quantvex status` — **Done**
- [ ] `quantvex repair` — Planned

## 3. Application
- [ ] `quantvex think` — Planned; add to help only when the interactive application runtime is implemented.
- [ ] `quantvex stop` — Planned
- [ ] `quantvex restart` — Planned

## 4. Updates
- [ ] `quantvex update` — Planned
- [ ] `quantvex update --check` — Planned
- [ ] `quantvex update --main` — Planned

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
- [x] `quantvex help`
- [x] `quantvex --help`
- [x] `quantvex -h`
- [x] `quantvex version`
- [x] `quantvex awaken`
- [x] `quantvex reset_setup`
- [x] `quantvex status`

### Not yet implemented
- [ ] `quantvex think` — reserved as the future command to launch the active Multi-Minds experience. The previous `start` command is not advertised because the interactive application runtime is not yet implemented.

## Planning and help-publication rule

1. Plan commands in this categorized inventory.
2. Implement the command and verify its actual behaviour.
3. Mark it **Done** here.
4. Only then add it to the help output in the Python CLI and both native launchers (Windows and POSIX).
5. Keep all three help outputs synchronized.

Planned commands must never appear in user-facing help. A command is not **Done** merely because its name is accepted by an argument parser or launcher.
