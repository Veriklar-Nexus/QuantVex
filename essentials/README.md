# QuantVex Essentials

`essentials/` contains the project-managed execution infrastructure required to prepare and operate QuantVex. It is separate from application source code (`core/`) and user-owned content (`data/`).

## Runtime layout

- `runtime/python/` — managed Python runtimes.
- `runtime/tools/` — pinned standalone tools, including uv.
- `runtime/environment/` — project virtual environments.
- `runtime/packages/` — package downloads and caches.
- `runtime/manifests/` — pinned runtime and dependency definitions.
- `runtime/state/` — environment verification and installation state.
- `runtime/temp/` — temporary setup and update staging.
- `runtime/xdg/` — project-local XDG configuration and data.
- `runtime/validation/` — independently loadable runtime validators, grouped by Python, tools, and environment checks. Each check has matching PowerShell (`.psm1`) and POSIX shell (`.sh`) implementations.
- `runtime/bootstrap.ps1` and `runtime/bootstrap.sh` — native runtime preparation entry points.

Generated runtimes, environments, tools, caches, state and temporary files remain inside `essentials/runtime/`. User settings, credentials, profiles and generated user content belong in `data/`, never here.
