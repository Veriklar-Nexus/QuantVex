# How to Use QuantVex

This guide describes the QuantVex alpha as it is implemented in the current repository.

QuantVex currently provides project setup, environment verification, diagnostics, version information, and update workflows. The interactive AI application runtime is not available in this build.

## 1. Requirements

- Windows, Linux, or macOS on a platform supported by the project runtime manifests.
- Permission to read and write inside the QuantVex project directory.
- An internet connection for initial runtime/tool downloads and update checks or downloads.
- A system-wide Python installation is not required. QuantVex uses a pinned, project-managed Python runtime and project-local tools.

## 2. Get the project

Download or clone the QuantVex repository and place the project directory where you want to keep it.

Open a terminal inside the project directory, or one of its subdirectories. QuantVex resolves the project from the current directory and uses that project's own launcher and runtime.

## 3. Set up QuantVex

Run Setup through the local project entry point.

**Windows PowerShell:**

```powershell
.\quantvex.cmd setup
```

**Linux or macOS:**

```sh
./quantvex setup
```

Setup identifies the host and registers the project locally, prepares the pinned runtime tools and Python environment, creates the project virtual environment, synchronizes dependencies, and verifies the prepared environment.

If the installation is already healthy, Setup uses a short path and displays:

```text
Hey! QuantVex is already set up.
✓ Let's get to work!
```

Setup keeps project registration, runtime files, tools, dependencies, caches, temporary files, and state within the project directory. It does not add QuantVex to the user or system PATH, modify shell profiles, or create a global command registration.

If the project is moved or used on another operating system, run Setup through that project's local entry point so its project identity and environment can be checked and prepared for the current location and platform.

## 4. Run CLI commands

Use the local entry point from inside the project directory.

| Command | Current behavior |
|---|---|
| `help` | Displays the available CLI commands. |
| `version` | Displays the installed QuantVex version, release stage, and channel. |
| `setup` | Prepares the project environment, or returns immediately when the existing environment is healthy. |
| `doctor` | Runs the available Setup and environment diagnostics. It does not perform repairs. |
| `update` | Opens the interactive Release/Main channel selector and checks the selected update source. |
| `start` | The command is present, but the application entry point is not included in this build, so the application cannot currently be started. |

Examples:

**Windows PowerShell**

```powershell
.\quantvex.cmd help
.\quantvex.cmd version
.\quantvex.cmd doctor
.\quantvex.cmd update
```

**Linux or macOS**

```sh
./quantvex help
./quantvex version
./quantvex doctor
./quantvex update
```

On Windows, you can optionally enable the bare `quantvex` command for the current PowerShell session by dot-sourcing the activation helper:

```powershell
. .\core\launcher\windows\Enable-QuantVex.ps1
```

This is session-only. It does not modify PATH or your PowerShell profile.

## 5. Update channels

Run:

```text
quantvex update
```

Choose one of the channels in the interactive menu:

- **Release** — checks the latest eligible official GitHub Release against the installed product version. If a newer release is available, the CLI offers it for selection. Release-package installation is not currently available; selecting it does not change the installation.
- **Main** — available when the local `dev/` directory is present. It compares the installed checkout with the exact latest commit on the public Main branch. If a newer commit is available and you select it, QuantVex downloads that commit into project-local temporary storage, validates and stages the source, applies eligible files, and runs post-update environment verification.

The Main update workflow does not create a pre-update backup or provide automatic rollback. If applying an update or its verification fails, manual repair may be required. Keep the project directory accessible and do not interrupt the update while files are being applied.

The channel is selected interactively each time; no update channel is persisted.

## 6. Troubleshooting

- Run commands from inside the QuantVex project directory.
- Use that project's local launcher: `quantvex.cmd` on Windows or `./quantvex` on Linux/macOS.
- If Setup has not completed, run `setup` before using commands that require the prepared environment.
- Run `doctor` to identify available Setup and environment issues.
- If Setup or an update reports an error, review the project-local diagnostic logs under `data/logs/`. Remove credentials or other sensitive information before sharing a log.

## 7. Project files and data

- `core/` contains the launchers and control-center implementation.
- `essentials/runtime/` contains the project-managed runtime, tools, virtual environment, dependency manifests, caches, temporary files, and environment state.
- `data/` contains project registration records and diagnostic logs.
- `dev/` contains local developer tooling. Its presence enables the developer-only Main update channel.

Keep API credentials, private keys, and other secrets out of source files, examples, logs, and public issue reports.

QuantVex is an alpha project. Its current CLI and environment-preparation capabilities should not be treated as a stable or production-ready AI application.
