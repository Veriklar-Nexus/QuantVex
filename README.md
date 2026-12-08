# QuantVex

**A new approach to AI-assisted work is taking shape.**

QuantVex is an independent AI-agent project in its early stages. We are building toward an experience that can do more than simply respond to prompts: one that can understand what people are trying to achieve and help turn that intent into useful work.

We believe the next generation of AI tools should be more adaptable, capable and practical. QuantVex is our attempt to explore that direction - thoughtfully, step by step.

> [!IMPORTANT]
> **Current stage: Pre-alpha**
>
> QuantVex is not yet a ready-to-use AI product. The repository contains an evolving application and command-line foundation. Model connectivity and full agent reasoning are not implemented; the current interactive receiver is a verified placeholder.

## Be part of what comes next

Meaningful projects are built by people who care about the problem, think critically and do the work. We are interested in connecting with curious engineers, researchers, builders and thoughtful contributors who want to help shape an ambitious project from its foundations.

We particularly value people who bring:

- Strong engineering fundamentals and a willingness to test assumptions
- Interest in AI agents, Python systems, runtime engineering and developer experience
- Care for reliability, security, maintainability and clear documentation
- Initiative, honest communication and the ability to deliver focused work
- Respect for collaboration, confidentiality and shared responsibility

You do not need to know everything about the project to start a conversation. We are happy to meet people through practical technical work and learn where their strengths can contribute.

### Ways to get involved

As QuantVex develops, there may be different ways to take part:

| Opportunity | How you can contribute |
|---|---|
| **Project contributions** | Work on specific tasks or projects where your skills can make a meaningful difference. |
| **Area ownership** | Take responsibility for a particular area and help develop it further. |
| **Community building** | Help grow, guide and manage the QuantVex community, with opportunities to share in its growth and long-term success. |
| **Core-team collaboration** | Work more closely with us in shaping and building QuantVex. |

We believe meaningful contributions should create meaningful opportunities. As people demonstrate their capabilities, commitment and ability to take responsibility, new possibilities for collaboration, leadership and shared success can grow naturally.

Interested in learning how collaboration works? Read [CONTRIBUTING.md](CONTRIBUTING.md).

## What needs work

QuantVex is being developed incrementally. The following are visible areas where practical engineering contributions can make a difference:

| Area | Where work is focused |
|---|---|
| **Bootstrap and runtime** | Improve setup reliability, runtime discovery and platform-specific behavior. |
| **CLI and diagnostics** | Strengthen setup, status, health checks and error reporting. |
| **Python foundations** | Improve maintainability, packaging and application lifecycle. |
| **Agent foundations** | Develop reliable interfaces and the foundations needed for future model-connected behavior. |
| **Testing and quality** | Add regression coverage, CI checks and reproducible verification. |
| **Security and updates** | Review installation boundaries, update safety and dependency handling. |
| **Documentation** | Make the existing implementation easier to understand, install and test. |

The exact task and its scope will be agreed before work begins. We distinguish implemented behavior from work that is still planned or under investigation.

## Project status

QuantVex is in pre-alpha development. Interfaces and implementation details may change.

| Area | Current state | Direction |
|---|---|---|
| Bootstrap | Root-level `setup.cmd` is available; the current bundled runtime and dependencies are Windows-focused. | More reliable setup, runtime discovery and verified platform support. |
| CLI | Setup, status, doctor, start and update workflows are present. | More complete diagnostics and stable command behavior. |
| Interactive console | Opens the current placeholder receiver. | A complete, model-connected agent experience. |
| Agent behavior | Full request reasoning and execution are not implemented. | Build capability incrementally and verify each stage. |
| External model providers | Complete provider connectivity is not implemented. | Reliable provider integration when that work is ready. |
| Updates | Release and developer-source update paths are present in the development code. | Broader release, recovery and installation verification. |

> QuantVex should not be relied on as a stable API or production deployment. The presence of a command or development component does not mean the complete future capability is available.

## Getting started

The current setup flow is Windows-focused. Linux and macOS bootstrap paths exist, but complete native runtime and dependency support for those platforms has not been verified.

### Prerequisites

- **Windows:** Use Command Prompt or PowerShell. The project bootstrap invokes the bundled QuantVex application setup; a separate system-wide Python installation is not listed as a prerequisite for the Windows path.
- **Linux or macOS:** Use a POSIX-compatible shell and Python 3.13 or newer. Native runtime and dependency support on these platforms has not yet been fully verified.
- **Getting the source:** Downloading the repository archive does not require Git. Git is needed only if you choose to clone the repository or use Git-based workflows.
- Keep the project in a directory where your user account has permission to read and write files.

The bootstrap does not ask you to install project dependencies globally. Do not place API credentials or other secrets in source files, examples or public issue reports.

1. Download or clone the repository.
2. Keep the project in the directory where you want it installed.
3. Open a terminal in the project directory and run the bootstrap.

**Windows Command Prompt**

```cmd
setup.cmd
```

**Windows PowerShell**

```powershell
.\setup.cmd
```

**Linux or macOS**

```sh
sh ./setup.cmd
```

The bootstrap is designed to prepare the project in place. It should not move the project directory, its `.git` metadata or neighboring directories.

After setup, use the root launcher from the project directory.

**Windows Command Prompt**

```cmd
quantvex status
quantvex doctor
quantvex start
```

**Windows PowerShell**

```powershell
.\quantvex.cmd status
```

PowerShell does not search the current directory for bare commands, so use the explicit relative path unless you separately configure a command path.

## CLI commands

| Command | Purpose |
|---|---|
| `quantvex setup` | Prepare the local application environment. |
| `quantvex status` | Check installation readiness and report release availability. |
| `quantvex doctor` | Run installation diagnostics. |
| `quantvex start` | Open the current interactive receiver (placeholder). |
| `quantvex update` | Update from an official GitHub Release when one is available. |
| `quantvex update --main` | Update from the development branch in a developer installation. |

Updates are user-initiated. The development-branch update is restricted to developer installations.

## Repository overview

```text
application/    Application implementation, runtime and control center
data/           Persistent installation and user-owned data
dev/            Development configuration and tests
quantvex_mind/  Core agent and prompt-receiver implementation
setup.cmd       Project bootstrap entry point
quantvex.cmd    Root Windows CLI forwarding launcher
```

## Project documents

| Document | What it covers |
|---|---|
| [CONTRIBUTING.md](CONTRIBUTING.md) | Collaboration opportunities, contribution paths, expectations and how to get involved. |
| [SECURITY.md](SECURITY.md) | Security limitations and private vulnerability-reporting guidance. |

## Get in touch

Interested in contributing, taking responsibility for an area or helping grow the QuantVex community?

We would love to hear from you. For contributor, collaborator, research and partnership enquiries, contact **[dhaval@veriklarnexus.com](mailto:dhaval@veriklarnexus.com)**. Tell us a little about yourself, what interests you about QuantVex and how you would like to contribute. Please do not send credentials, private keys or other sensitive information in an initial enquiry.

Let's explore what we can build together.

---

**QuantVex - built step by step, with people who believe in what comes next.**
