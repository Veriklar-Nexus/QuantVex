# QuantVex

**Experimental modular AI agent platform — under active development**

> QuantVex is not yet a ready-to-use product. Model connectivity and agent reasoning are not implemented, and the current CLI receiver is a verified placeholder.

QuantVex aims to become an independent agent platform between people and external AI model providers. Its planned role is to understand requests, plan work, coordinate specialized capabilities, and support personal workflows.

## Why contribute

We are looking for contributors who want to help build an open AI-agent platform from an early stage.

We especially need help with:

- Cross-platform bootstrap and Python runtime discovery
- Agent lifecycle and provider-neutral interfaces
- CLI implementation and diagnostics
- Automated tests and continuous integration
- Architecture and technical documentation
- Review of security and update workflows

Before proposing a substantial contribution, read the [contribution guide](CONTRIBUTING.md) and join the relevant repository Discussion.

## Project status

QuantVex is in pre-alpha development. Interfaces, architecture, and implementation details may change.

| Area | Current state | Development direction |
|---|---|---|
| Bootstrap | A root-level `setup.cmd` exists; Windows runtime and dependencies are currently bundled | Reliable relocation and cross-platform runtime discovery |
| CLI | Setup, status, doctor, start, and update workflows exist | More complete commands and stable interfaces |
| Interactive console | Connected to a verified placeholder receiver | Real model connectivity and agent reasoning |
| Agent coordination | Early implementation and architecture are under development | Request planning and specialized agent coordination |
| External providers | Not implemented | Provider-neutral adapters and configuration |
| Updates | Verified stable-release and source update workflows exist | Broader testing and release packaging |

Do not rely on QuantVex as a stable API or production deployment.

## How to contribute

Start with one of these concrete areas:

- `help wanted` — collaborate on a scoped feature or implementation
- `good first issue` — begin with a small, reviewable contribution
- [Bootstrap challenge](../../discussions/1) — help design and test portable runtime discovery
- [Architecture discussions](../../discussions) — propose interfaces and implementation approaches

Useful first contributions include:

- Testing the bootstrap on Windows, Linux, or macOS
- Documenting runtime and architecture detection rules
- Adding bootstrap failure cases and diagnostics
- Defining provider and agent interfaces
- Adding unit tests for CLI workflows
- Improving setup and architecture documentation
- Adding cross-platform CI smoke tests

For substantial work, open a Discussion before implementation so maintainers can align scope and design.

## Development setup

The repository currently provides a Windows-focused bundled runtime. Linux and macOS launch through a POSIX section of `setup.cmd`, but runtime and dependency support for those platforms is not complete.

### Source checkout

```text
setup.cmd
```

On Windows Command Prompt:

```cmd
setup.cmd
```

On Windows PowerShell:

```powershell
.\setup.cmd
```

On Linux or macOS:

```sh
sh ./setup.cmd
```

The bootstrap runs inside the downloaded project directory. It does not move project files or the `.git` directory.

### Developer tooling

Development configuration lives in [`dev/`](dev/), including Ruff, pytest configuration, and the development requirements lock file.

Run development commands from the repository root. See [`dev/CLI_COMMANDS.md`](dev/CLI_COMMANDS.md) for the current CLI command specification and [`dev/pyproject.toml`](dev/pyproject.toml) for tool configuration.

## Repository layout

```text
application/    Application implementation, runtime, and control center
quantvex_mind/  Core agent and model-facing implementation
dev/            Developer configuration and tests
setup.cmd       Project bootstrap entry point
```

## CLI commands

- `quantvex setup` — prepare the installed application
- `quantvex status` — inspect environment readiness and notify about a newer stable release
- `quantvex doctor` — run diagnostics
- `quantvex start` — open an interactive console connected to the current placeholder receiver
- `quantvex update` — update from the latest official GitHub Release
- `quantvex update --main` — source update from `main` for developer installations

The complete command specification is maintained in [`dev/CLI_COMMANDS.md`](dev/CLI_COMMANDS.md).

## Licensing and contribution terms

QuantVex's public license and contribution terms have not yet been finalized. The source boundary and license for contributions should be confirmed before this repository is used for redistributable work or substantial third-party contributions.

For questions about proposed contributions that may affect licensing or ownership, discuss them before opening a pull request.

## Join the development

- Read [CONTRIBUTING.md](CONTRIBUTING.md)
- Review open [issues](../../issues)
- Join [Discussions](../../discussions)
- Start with the [universal bootstrap discussion](../../discussions/1)
