# QuantVex

**One vision. Multiple minds. Unlimited possibilities.**

## AI Is Powerful. But Is It Working for You?

AI is becoming more capable every day. But access to powerful AI is only part of the opportunity. The bigger question is whether AI can understand what matters to you, adapt to your requirements, and work in the way your goals demand.

Most AI experiences are built for general-purpose conversations or specific domains. We believe the next step is more personal: AI that understands context, works with your requirements, and brings the right specialized intelligence together to help you get things done.

## Our Vision

**QuantVex is a custom AI agent with multiple minds — designed around people, their needs, and the way they work.**

We are exploring a different approach to AI: bringing specialized capabilities together under one coordinated experience, so the system can adapt to the task instead of forcing every task into the same way of working.

We are building this vision step by step. We distinguish what exists today from what we are still working towards; the ideas described here are a direction, not a claim that every capability is already available.

## Be Part of the Journey

We welcome curious minds, builders, researchers, and innovators who want to explore what AI can become. If you share this vision, we would love to connect and build something meaningful together.

---
## What is QuantVex?

QuantVex is being developed as an independent agent platform that sits between a user and external AI model providers. Its intended role is to understand requests, plan work, coordinate specialist agents and tools when needed, and return useful, evidence-based results.

The product is being built progressively: first a small, complete working agent; then domain-specialist execution, controlled model and tool allocation, optional capabilities, and broader integrations. The long-term vision is modular and multi-domain, but the current codebase is still at its foundation stage.

## Product principles

- **Independent identity:** QuantVex is its own product, not a clone of another agent framework.
- **Local-first foundation:** Begin with a self-contained local application; hosted capabilities are a later product stage.
- **Progressive delivery:** Build and verify one useful capability at a time instead of implementing speculative architecture all at once.
- **Provider-mediated inference:** The intended product uses external model-provider APIs; QuantVex is not intended to host its own model inference service.
- **Modularity:** Users should ultimately be able to select the capabilities they need.
- **Data protection:** Application updates and repairs must preserve user-owned settings, credentials, profiles, generated files, and outputs.
- **Honest status:** Implemented, verified, planned, and future capabilities are kept distinct.

## Current repository contents

The current foundation includes:

- A project-managed Windows Python runtime and `uv` tooling.
- A Control Center CLI for environment setup, status, and verification.
- Separate application and development Python environments.
- The initial `quantvex_mind` package, including a Knowledge Store and a minimal QV prompt receiver.
- Development tests and Ruff quality checks.

### What is not complete yet

The current QV prompt receiver is deliberately minimal and is not yet connected to Research MD. The repository does not yet provide a complete end-to-end agent workflow, semantic intent identification, model-provider execution, model routing, tool execution, delegated task orchestration, or a finished user interface. Release packaging, full relocation/recovery validation, and production-grade data-store hardening also remain future work.

## Architecture direction

The intended organizational model is:

```text
User
  │
  ▼
QV — Main Brain
  │
  ▼
MD — Domain Specialist
  │
  ▼
GM — Bounded specialist subagent

SM — Centralized management of Expert and Tool Stores
```

This is the approved product direction, not a claim that the full hierarchy is implemented today. QV retains responsibility for the user's overall request. Domain specialists receive bounded work. The Store Manager is a centralized allocation and governance responsibility, not another task-delegation tier.

## Current development environment

The current bundled development foundation targets **Windows x64**.

From PowerShell at the repository root:

```powershell
.\application\control_center\quantvex.cmd status
.\application\control_center\quantvex.cmd setup
.\application\control_center\quantvex.cmd verify
```

Run the development checks after setup:

```powershell
.\dev\.venv\Scripts\pytest.exe -c dev\pyproject.toml dev\tests
.\dev\.venv\Scripts\ruff.exe check --config dev\pyproject.toml application\control_center quantvex_mind dev\tests
.\dev\.venv\Scripts\ruff.exe format --check --config dev\pyproject.toml application\control_center quantvex_mind dev\tests
```

The Control Center resolves paths relative to the project root and records local runtime registration under `data/registration/`. No separately installed Python or `uv` is required for the current bundled Windows setup.

**Testing note:** The Knowledge Store's ordinary unit tests use a fake database driver and do not prove encryption. SQLCipher integration checks are separate and require the application SQLCipher dependency. A successful test run is not, by itself, a production security certification.

## Project documentation

- **README** — repository overview, verified current state, and development entry point.
- **SECURITY.md** — security scope and vulnerability-reporting guidance.
- **QuantVex Vision** and **QuantVex Development** — internal master documents maintained separately from this repository. They contain product strategy and detailed internal planning and are intentionally not published here.

## Security and data boundaries

Do not commit API keys, passwords, tokens, private user data, local databases, runtime registration, generated outputs, backups, or internal planning documents. Local-only data directories are excluded by `.gitignore`. Review `git status` and the staged file list before any upload.

See [SECURITY.md](SECURITY.md) for the current security policy. Report a suspected vulnerability privately; do not publish exploit details in a public issue.

## Roadmap direction

The next implementation milestone is to connect QV to Research MD and establish the first local knowledge-catalogue lookup. Later milestones will progressively add a complete request workflow, provider-backed model access, bounded specialist execution, controlled tools, and a usable interface.

This is directional context, not a dated delivery commitment. Work advances only when the current step is sufficiently specified, implemented, and verified.

## Licensing and public release

QuantVex is intended to have a usable open-source basic edition, but its license, contribution terms, and public/private source boundary have not yet been finalized. This development repository is not a public release package. No license is granted by this README; do not assume that the code is available for reuse or redistribution until an explicit license is added.

## Project status

QuantVex is actively being developed. Interfaces, architecture, and implementation details may change. Do not rely on this repository as a stable API or production deployment.
