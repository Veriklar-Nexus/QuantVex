# QuantVex

**A new approach to AI-assisted work is taking shape.**

QuantVex is an independent AI-agent project in its early stages. We are building toward an experience that can do more than simply respond to prompts: one that can understand what people are trying to achieve and help turn that intent into useful work.

We believe the next generation of AI tools should be more adaptable, capable and practical. QuantVex is our attempt to explore that direction - thoughtfully, step by step.

> [!IMPORTANT]
> **Current stage: Pre-alpha**
>
> QuantVex is not yet a ready-to-use AI product. This stage establishes the portable environment bootstrap, native launchers, project registration, environment checks and the initial CLI. The interactive Multi-Minds runtime, model connectivity and agent reasoning are not implemented.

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

QuantVex is at the `0.0.1-alpha.1` pre-alpha foundation stage. Interfaces and implementation details may change.

| Area | Current state |
|---|---|
| Environment bootstrap | Native Windows and POSIX bootstrap paths use pinned Python and uv versions, verify downloaded uv archives and keep runtime/cache data inside the project. |
| Project setup | System detection and project registration are implemented for the supported platform identifiers. |
| CLI | `help`, `version`, `awaken` and `status` are implemented and exposed through the root launchers. |
| Environment state | The CLI records and checks project identity, runtime versions, lockfile metadata and environment paths. |
| Interactive Multi-Minds runtime | Not implemented yet. |
| Model providers and agent reasoning | Not implemented yet. |
| Updates, repair and advanced diagnostics | Planned; not part of this CLI stage. |

> QuantVex should not be relied on as a stable API or production deployment. The presence of a command or development component does not mean the complete future capability is available.

## Getting started

The repository provides native Windows and POSIX launchers. The bootstrap downloads the pinned uv tool, prepares the pinned managed Python runtime and creates the project virtual environment. A system-wide Python installation is not required.

### Prerequisites

- **Windows:** Use Windows PowerShell or Command Prompt.
- **Linux or macOS:** Use a POSIX-compatible shell with standard system utilities and `curl` available.
- **Getting the source:** Downloading the repository archive does not require Git. Git is needed only if you choose to clone the repository or use Git-based workflows.
- Keep the project in a directory where your user account has permission to read and write files.

The bootstrap keeps managed runtimes, dependencies, caches and temporary data inside `essentials/runtime/`. Do not place API credentials or other secrets in source files, examples or public issue reports.

1. Download or clone the repository.
2. Keep the project in the directory where you want it installed.
3. Open a terminal in the project directory and run the root launcher.

**Windows Command Prompt**

```cmd
quantvex.cmd awaken
```

**Windows PowerShell**

```powershell
.\quantvex.cmd awaken
```

**Linux or macOS**

```sh
./quantvex awaken
```

After setup, check the environment with `quantvex status`.

PowerShell does not search the current directory for bare commands, so use the explicit relative path unless you separately configure a command path.

## CLI commands

| Command | Purpose |
|---|---|
| `quantvex help` | Show available commands. |
| `quantvex version` | Show the installed product version. |
| `quantvex awaken` | Prepare or synchronize the project environment. |
| `quantvex status` | Inspect the current environment and report readiness. |

Only implemented commands are listed here. Interactive runtime, diagnostics, repair, configuration and update commands will be documented when implemented.

## Repository overview

```text
core/           Control Center, application source and native launchers
essentials/     Managed runtime, dependencies, tools and environment state
data/           Persistent installation and user-owned data
dev/            Developer documentation and versioning tools
quantvex        Root POSIX launcher
quantvex.cmd    Root Windows launcher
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
