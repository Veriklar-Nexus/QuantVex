# CLI Design Documents

This directory contains detailed design and orchestration references for QuantVex CLI commands that coordinate multiple modules, validators, processes, or recovery stages.

These documents describe command ownership, orchestration order, child responsibilities, validators, decision points, state changes, and failure handling. They distinguish implemented behavior from planned behavior.

## Documents

- [Doctor CLI](DOCTOR.md) — diagnostic ownership, validators, and pre-Setup/post-Setup behavior.
- [Setup CLI](SETUP.md) — setup orchestration, registration, runtime preparation, dependency synchronization, and verification.
- [Update CLI](UPDATE.md) — five-child Update Orchestrator, implemented release check, and staged implementation plan for download, backup, installation, and post-update verification.

## Documentation rules

1. Create a separate document for each orchestration-level CLI when its workflow is too complex for the general command inventory.
2. Document purpose, ownership, entry points, call sequence, validators, branching conditions, state changes, failure paths, and platform differences.
3. Clearly distinguish implemented behavior from placeholders and planned behavior.
4. Update the relevant document whenever implementation changes affect its flow, function order, child ownership, or recovery behavior.
5. Keep `dev/docs/CLI_COMMANDS.md` as the concise command inventory and implementation-status reference.
6. Add commands to public help only after their actual behavior is implemented and verified.
