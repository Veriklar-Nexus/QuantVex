# QuantVex

QuantVex is an independent, local-first agent platform under active development.
This repository contains its current Windows environment foundation and the first
Python intelligence components. It is an early development build, not a finished
agent application or public release package.

## Current capabilities

- Project-managed CPython 3.14.10 and uv runtime tools.
- Control Center CLI for environment status, setup and verification.
- Separate application and development Python environments.
- QV prompt receiver (currently a deliberately minimal placeholder response).
- Initial encrypted Knowledge Store implementation for domain and intent catalogue data.

The current QV receiver is not yet connected to Research MD. Domain/subdomain/intent
identification, AI provider execution, model routing, tools, task orchestration and
user-facing interfaces are not yet implemented as an end-to-end workflow.

## Requirements

- Windows x64 for the currently bundled runtime and Control Center scripts.
- No separately installed Python or uv is required for the initial Windows setup.

## Prepare the development environment

Run these commands from the repository root in PowerShell:

```powershell
.\application\control_center\quantvex.cmd status
.\application\control_center\quantvex.cmd setup
.\application\control_center\quantvex.cmd verify
```

The Control Center discovers paths relative to the project root, creates the
application environment, creates the development environment when `dev/` exists,
synchronizes development tools from the lock file, and records local runtime
registration under `data/registration/`.

## Tests and checks

```powershell
.\dev\.venv\Scripts\pytest.exe -c dev\pyproject.toml dev\tests
.\dev\.venv\Scripts\ruff.exe check --config dev\pyproject.toml application\control_center quantvex_mind dev\tests
.\dev\.venv\Scripts\ruff.exe format --check --config dev\pyproject.toml application\control_center quantvex_mind dev\tests
```

The Knowledge Store's ordinary unit tests use a fake database driver and do not
prove encryption. The SQLCipher integration test requires the application SQLCipher
dependency to be installed in the application environment.

## Development status

This repository is a work in progress. Runtime bootstrap when Python or uv is absent,
release packaging, relocation/recovery verification, production database hardening,
and a complete working agent workflow remain future work. Do not treat this repository
as a production-ready or stable release.
