# How to Use QuantVex

This guide covers the current alpha installation and command-line interface. It describes commands and behavior available in the repository today.

QuantVex is in an early alpha stage. The interactive AI-agent runtime and model connectivity are not yet available.

## 1. Requirements

- A supported Windows, Linux or macOS system.
- Your user account must have permission to read and write in the project directory.
- A system-wide Python installation is not required. QuantVex prepares its pinned, project-managed runtime and tools.

## 2. Get the project

Download the repository archive or clone the repository. Place the project directory where you want QuantVex to remain installed.

## 3. Initial installation

The first launch registers the project and makes the `quantvex` command available to your user account. Start the QuantVex setup entry point supplied in the project package and allow it to complete.

The initial registration is platform-dependent because each operating system has its own command-discovery mechanism. This is a one-time bootstrap step; it is not part of the regular CLI interface.

After registration, open a new terminal session. From then on, use the same commands on Windows, Linux and macOS:

```text
quantvex setup
quantvex help
quantvex version
quantvex status
quantvex doctor
quantvex update
```

QuantVex registers the command for the current user; it does not require administrator privileges or modify system-wide PATH settings. On POSIX systems, registration uses a writable directory already present in your PATH. If no suitable directory is available, setup reports that command registration is pending. The command must be made available through a user-writable PATH directory before the common CLI commands can be used.

Keep the project in its intended location. If you move it or use it on another operating system, run the setup entry point again to refresh project registration and CLI integration.

## 4. CLI commands

Use the same commands on Windows, Linux and macOS:

| Command | Purpose |
|---|---|
| `quantvex help` | Display the available commands and usage. |
| `quantvex version` | Display the installed version, release stage and channel. |
| `quantvex setup` | Prepare or repair the project environment and refresh registration. |
| `quantvex status` | Check project registration, runtime, pinned tools, packages and environment readiness. |
| `quantvex doctor` | Run the available setup diagnostics and report issues that need attention. |
| `quantvex start` | Request startup of the interactive QuantVex application. The application runtime is not included in this alpha build, so this command is not currently usable. |
| `quantvex update` | Choose Release or Main. Main can download, stage, apply and verify the latest commit. Release currently performs availability checks only. |

### Update channels

The update command asks you to choose one of these channels:

- **Release** — checks for the latest official published release.
- **Main** — checks the public Main branch for a newer commit.

Selecting **Main** starts the update workflow: QuantVex downloads the exact commit into `essentials/runtime/temp/update/`, validates the extracted source, stages and applies eligible files, then verifies the installed environment.

The pre-update backup and automatic rollback stages are not implemented yet. If installation or post-update verification fails, manual repair may be required. Keep the project directory accessible and do not interrupt an update once file application begins.

Selecting **Release** currently checks availability only; release-package installation is not yet enabled.

## 5. Troubleshooting

- If the `quantvex` command is not found after initial setup, open a new terminal session and verify that the registered integration directory is included in your user PATH.
- On Linux or macOS, if setup reports that registration is pending, make a user-writable command directory available in PATH and run the setup entry point again.
- If the project has been moved or is being used on a different operating system, run the setup entry point again to refresh registration.
- Run `quantvex status` to see whether the environment is ready.
- Run `quantvex doctor` to identify setup issues.
- If a setup error occurs, review the diagnostic log stored under `data/logs/` and remove any sensitive information before sharing it.

## 6. Project data and safety

- Managed runtime files, tools, dependencies, caches and temporary files are kept within the project's `essentials/runtime/` directory.
- Persistent project data, registration records and setup logs are stored under `data/`.
- Do not place API credentials, private keys or other secrets in source files, examples, logs or public issue reports.
- QuantVex is an alpha project and is not intended for production use.

For project information, contribution guidance and security reporting, see the documents linked from [README.md](README.md).
