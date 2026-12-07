# Contributing to QuantVex

Thank you for your interest in helping develop QuantVex.

QuantVex is experimental and pre-alpha. Large parts of the architecture and public interfaces may change. Start with a Discussion or issue for substantial work rather than beginning with a large pull request.

## Where help is needed

Good areas to contribute include:

- Cross-platform bootstrapping and runtime discovery
- Agent lifecycle and model-provider abstractions
- CLI behavior and diagnostics
- Test coverage and CI
- Documentation and architecture specifications
- Security and update workflows

Use the `good first issue` and `help wanted` labels to find scoped tasks.

## Before you start

1. Check open issues and Discussions for overlapping work.
2. Explain the problem and proposed approach in an issue or Discussion.
3. For architectural changes, ask for maintainer feedback before implementation.
4. Keep each pull request focused on one behavior or problem.
5. Document assumptions and platform-specific behavior.

## Development setup

QuantVex currently bundles a Windows x86_64 Python runtime. Linux and macOS support is part of the active cross-platform work.

From the repository root:

```cmd
setup.cmd
```

For source development and tooling, inspect:

- [`dev/pyproject.toml`](dev/pyproject.toml)
- [`dev/requirements-dev.in`](dev/requirements-dev.in)
- [`dev/requirements-dev.lock`](dev/requirements-dev.lock)
- [`dev/CLI_COMMANDS.md`](dev/CLI_COMMANDS.md)

Do not assume a host-wide Python installation or globally installed package is available. The project is designed around its own runtime and environment where possible.

## Tests and quality checks

- Add tests under `dev/tests/` when behavior is testable.
- pytest configuration is declared in `dev/pyproject.toml`.
- Ruff configuration and target Python version are declared in `dev/pyproject.toml`.
- Use `quantvex doctor` to inspect developer installation diagnostics when available.
- Test platform-specific code on the platform it affects whenever possible.

When a change affects the bootstrap, report:

- Operating system and version
- CPU architecture
- Command used
- Repository location and whether it was a ZIP, clone, or relocation
- Complete error output

## Pull requests

A useful pull request should include:

- A short explanation of the problem
- The implementation approach
- How it was tested
- Known limitations
- Links to the related issue or Discussion
- Any follow-up work intentionally left out

Small, reviewable changes are preferred. If the implementation is incomplete or experimental, describe that clearly.

## Code scope

Keep changes aligned with the current stage of the project:

- Prefer interfaces that can be tested independently.
- Do not represent placeholder behavior as finished agent functionality.
- Avoid committing generated runtime or environment files unless they are intentionally part of the feature.
- Do not introduce secrets, credentials, local paths, or personal data.
- Discuss dependency additions before adding them.

## Security

Do not publish secrets or vulnerabilities in public issues or pull requests. Follow [`SECURITY.md`](SECURITY.md) for responsible reporting.

## Licensing and third-party contributions

QuantVex's public license and contribution terms are not finalized. Discuss substantial work or external ownership concerns before implementation or submission.

By discussing or submitting a contribution, describe clearly whether the work is original or based on existing third-party code and provide attribution for any third-party material.

## Conduct

Use respectful, technically specific language. Critique the proposal and implementation, not the person.
