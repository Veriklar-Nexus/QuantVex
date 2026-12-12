# Runtime validation

Runtime validators are small, read-only checks. Load only the checks needed by a caller.

## Modules

| Area | PowerShell | POSIX shell | Exported function |
|---|---|---|---|
| Tools | `tools/executable_version.psm1` | `tools/executable_version.sh` | `Test-QVExecutableVersion` / `qv_test_uv_version` |
| Python runtime | `python/python_runtime.psm1` | `python/python_runtime.sh` | `Test-QVPythonRuntime` / `qv_test_python_runtime` |
| Virtual environment | `python/virtual_environment.psm1` | `python/virtual_environment.sh` | `Test-QVVirtualEnvironment` / `qv_test_virtual_environment` |
| Environment state | `environment/environment_state.psm1` | `environment/environment_state.sh` | `Test-QVEnvironmentStateIdentity`, `Test-QVEnvironmentState` / `qv_test_environment_state_identity`, `qv_test_environment_state` (pass the managed Python executable as the final argument) |
| Dependency sync | `environment/dependency_sync.psm1` | `environment/dependency_sync.sh` | `Get-QVDependencySyncPlan` / `qv_dependencies_need_sync` |

## Caller guidance

- PowerShell callers import the specific `.psm1` modules they need.
- POSIX callers source the specific `.sh` files they need.
- The bootstrap entry points load their required modules explicitly.
- Keep host/system identity and project-registration checks in `core/control_center/system/validation/`; do not move them here.
- Validators must remain read-only. Repair, installation, and synchronization belong to their calling workflows.
- When adding a check, implement both platform versions and add coverage before wiring it into bootstrap.
