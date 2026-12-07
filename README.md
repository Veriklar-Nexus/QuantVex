# QuantVex

**One vision. Multiple minds. Unlimited possibilities.**

## AI Is Powerful. But Is It Working for You?

AI is becoming more capable every day. But access to powerful AI is only part of the opportunity. The bigger question is whether AI can understand what matters to you, adapt to your requirements, and work in the way your goals demand.

Most AI experiences are built for general-purpose conversations or specific domains. We believe the next step is more personal: AI that understands context, works with your requirements, and brings the right specialized intelligence together to help you get things done.

## Our Vision

**QuantVex is a custom AI agent with multiple minds - designed around people, their needs, and the way they work.**

We are exploring a different approach to AI: bringing specialized capabilities together under one coordinated experience, so the system can adapt to the task instead of forcing every task into the same way of working.

We are building this vision step by step. We distinguish what exists today from what we are still working towards; the ideas described here are a direction, not a claim that every capability is already available.

## Be Part of the Journey

We welcome curious minds, builders, researchers, and innovators who want to explore what AI can become. If you share this vision, we would love to connect and build something meaningful together.

---
## What is QuantVex?

QuantVex is being developed as an independent agent platform that sits between a user and external AI model providers. Its intended role is to understand requests, plan work, coordinate specialist agents and tools when needed, and return useful, evidence-based results.

The product is being built progressively: first a small, complete working agent; then domain-specialist execution, controlled model and tool allocation, optional capabilities, and broader integrations. The long-term vision is modular and multi-domain, but the current codebase is still at its foundation stage.

## Setup

QuantVex uses **one root-level bootstrap file**: `setup.cmd`. It is a single hybrid script, not a Windows-only executable: the file extension does not stop a POSIX shell from interpreting its POSIX section.

- Windows Command Prompt: `setup.cmd`
- Windows PowerShell: `.\setup.cmd` (use the explicit path)
- Linux/macOS terminal: `sh ./setup.cmd`

Windows runs the CMD section; Linux/macOS run the POSIX section by passing the same file to `sh`. The current bundled Python runtime and application dependencies target Windows. On Linux/macOS, the bootstrap requires Python 3.13 or newer, but a complete native installation is not yet supported or verified. The permanent setup implementation remains under `application/control_center/`.

On a fresh ZIP download or Git clone, the bootstrap safely relocates project contents to the selected parent directory, preserving hidden Git metadata and refusing destination collisions. It removes itself only after successful setup. If setup fails, the bootstrap and recovery marker remain so setup can be retried. Existing installations run setup in place and keep the bootstrap.

## Licensing and public release

QuantVex is intended to have a usable open-source basic edition, but its license, contribution terms, and public/private source boundary have not yet been finalized. This development repository is not a public release package. No license is granted by this README; do not assume that the code is available for reuse or redistribution until an explicit license is added.

## Project status

QuantVex is actively being developed. Interfaces, architecture, and implementation details may change. Do not rely on this repository as a stable API or production deployment.


## CLI commands

- `quantvex setup` — prepare the installed application. The implementation lives in `application/control_center/setup/`; the root-level setup.cmd bootstrap is removed only after first-run setup succeeds. The permanent CLI launcher remains at `application/control_center/quantvex.cmd`.
- `quantvex status` — inspect environment readiness and notify about a newer stable release without installing it.
- `quantvex doctor` — run diagnostics. Every installation receives user-facing checks; developer installations also run source-quality and development-test checks when those capabilities are enabled in the installation manifest.
- `quantvex start` — open an interactive console connected to QV. The current QV receiver is a verified placeholder; model connectivity and agent reasoning are not implemented yet. Type `/exit` or `/quit` to close the session.
- `quantvex update` — update from the latest official GitHub Release. Available to both user and developer installations.
- `quantvex update --main` — developer-only update from GitHub `main`. A normal user installation receives an explicit restriction message and can still use `quantvex update` for stable releases.

The installation manifest is stored at `data/registration/installation.json`. It records the installation type (`user` or `dev`), installed version, source commit ID, update channel (`release` or `main`), and enabled capabilities. Installation type and update channel are independent: developers can use stable releases, while only developer installations can use `--main`.

Before an update, QuantVex creates and verifies a `pre_update_` backup under `data/backup/`. After the update and dependency reconciliation succeed, the installation manifest is atomically updated with the new version, commit ID, and channel. User data remains outside the release-managed update boundary.
