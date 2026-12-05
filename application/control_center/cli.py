"""QuantVex environment preparation CLI.

This bootstrap CLI intentionally uses only the Python standard library.
It prepares the project-managed environments; it does not implement Agent features.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def find_child(parent: Path, name: str) -> Path:
    """Find a direct child by name without depending on directory casing."""
    if not parent.is_dir():
        return parent / name
    for child in parent.iterdir():
        if child.name.casefold() == name.casefold():
            return child
    return parent / name


def platform_key() -> tuple[str, str]:
    """Return normalized operating-system and architecture keys."""
    system = platform.system().casefold()
    operating_system = {
        "windows": "windows",
        "linux": "linux",
        "darwin": "macos",
    }.get(system, system)
    machine = platform.machine().casefold()
    architecture = {
        "amd64": "x86_64",
        "x64": "x86_64",
        "x86_64": "x86_64",
        "aarch64": "arm64",
        "arm64": "arm64",
        "armv8": "arm64",
    }.get(machine, machine)
    return operating_system, architecture


def python_executable_name(operating_system: str | None = None) -> str:
    operating_system = operating_system or platform_key()[0]
    return "python.exe" if operating_system == "windows" else "python3"


def venv_python_path(environment: Path) -> Path:
    """Return the Python executable path for a platform-managed venv."""
    scripts = "Scripts" if platform_key()[0] == "windows" else "bin"
    executable = "python.exe" if scripts == "Scripts" else "python"
    return environment / scripts / executable


def tool_executable_path(scripts: Path, name: str) -> Path:
    suffix = ".exe" if platform_key()[0] == "windows" else ""
    return scripts / f"{name}{suffix}"


def resolve_layout() -> dict[str, Path]:
    """Resolve the root and supported development/installed directory layouts."""
    root = Path(__file__).resolve().parents[2]
    application = find_child(root, "application")
    if not application.is_dir():
        application = find_child(root, "Application")

    environment = find_child(application, "environment")
    control_center = find_child(application, "control_center")
    python_root = find_child(environment, "python")
    tools_root = find_child(environment, "tools")
    uv_name = "uv.exe" if platform_key()[0] == "windows" else "uv"
    uv_path = find_child(find_child(tools_root, "uv"), uv_name)

    data_root = root / "data"
    registration = find_child(data_root, "registration")

    dev_root = find_child(root, "dev")
    return {
        "root": root,
        "application": application,
        "environment": environment,
        "control_center": control_center,
        "python_root": python_root,
        "uv": uv_path,
        "application_venv": find_child(environment, ".venv"),
        "dev_root": dev_root,
        "dev_venv": find_child(dev_root, ".venv"),
        "registration": registration,
        "runtimes_registry": find_child(registration, "runtimes.json"),
    }


def discover_base_python(python_root: Path) -> Path | None:
    """Find a versioned project-managed CPython runtime for this platform."""
    if not python_root.is_dir():
        return None
    operating_system, architecture = platform_key()
    executable_name = python_executable_name(operating_system)
    candidates = sorted(
        (
            item / executable_name
            for item in python_root.glob(
                f"cpython-*-{operating_system}-{architecture}-none"
            )
            if item.is_dir() and not item.is_symlink()
        ),
        reverse=True,
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def run(
    command: list[str],
    *,
    check: bool = True,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        check=check,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        cwd=cwd,
    )


def python_details(python_exe: Path) -> dict[str, str]:
    code = (
        "import json,sys; "
        "print(json.dumps({'version':sys.version.split()[0],"
        "'executable':sys.executable,'prefix':sys.prefix,"
        "'base_prefix':sys.base_prefix}))"
    )
    result = run([str(python_exe), "-c", code])
    return json.loads(result.stdout.strip())


def environment_is_valid(venv_python: Path, base_python: Path) -> tuple[bool, str]:
    if not venv_python.is_file():
        return False, "virtual environment Python is missing"
    try:
        details = python_details(venv_python)
        expected_prefix = venv_python.parent.parent.resolve()
        actual_prefix = Path(details["prefix"]).resolve()
        expected_base = base_python.parent.resolve()
        actual_base = Path(details["base_prefix"]).resolve()
        if actual_prefix != expected_prefix:
            return False, "virtual environment prefix does not match its directory"
        if actual_base != expected_base:
            return False, "virtual environment uses an unexpected base Python"
        cfg = venv_python.parent.parent / "pyvenv.cfg"
        if not cfg.is_file():
            return False, "pyvenv.cfg is missing"
        cfg_text = cfg.read_text(encoding="utf-8", errors="replace").casefold()
        if "include-system-site-packages = false" not in cfg_text:
            return False, "system site-packages are not explicitly disabled"
        return True, f"Python {details['version']} — isolated"
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        return False, f"could not inspect environment: {exc}"


def inspect(layout: dict[str, Path]) -> dict[str, Any]:
    base_python = discover_base_python(layout["python_root"])
    uv_path = layout["uv"]
    result: dict[str, Any] = {
        "root": str(layout["root"]),
        "base_python": str(base_python) if base_python else None,
        "uv": str(uv_path) if uv_path.is_file() else None,
        "application_environment": None,
        "development_environment": None,
        "development_tools": None,
    }
    if base_python:
        result["base_python_version"] = python_details(base_python)["version"]
        app_valid, app_message = environment_is_valid(
            venv_python_path(layout["application_venv"]), base_python
        )
        result["application_environment"] = {
            "path": str(layout["application_venv"]),
            "valid": app_valid,
            "message": app_message,
        }
        if layout["dev_root"].is_dir():
            dev_valid, dev_message = environment_is_valid(
                venv_python_path(layout["dev_venv"]), base_python
            )
            result["development_environment"] = {
                "path": str(layout["dev_venv"]),
                "valid": dev_valid,
                "message": dev_message,
            }
            scripts = (
                layout["dev_venv"] / "Scripts"
                if platform_key()[0] == "windows"
                else layout["dev_venv"] / "bin"
            )
            result["development_tools"] = {
                name: tool_executable_path(scripts, name).is_file()
                for name in ("ruff", "pytest", "pre-commit")
            }
    return result


def print_status(report: dict[str, Any]) -> None:
    """Show concise application status for both users and developers."""
    print("\nQuantVex status\n")
    application = report.get("application_environment") or {}
    print(f"Application: {'Ready' if application.get('valid') else 'Setup required'}")
    if not application.get("valid"):
        print("Run 'quantvex setup' to prepare the application.")


def ensure_environment(uv_path: Path, base_python: Path, target: Path) -> None:
    venv_python = venv_python_path(target)
    valid, message = environment_is_valid(venv_python, base_python)
    if valid:
        print(f"  {message.capitalize()}.")
        return
    if target.exists() and not venv_python.exists():
        raise RuntimeError(
            "Sorry, an existing environment is incomplete. No files were changed. "
            "Please run 'quantvex setup' again or contact support "
            "if the issue continues."
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    print("  Preparing the environment...")
    result = run(
        [str(uv_path), "venv", "--python", str(base_python), str(target)],
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            "The environment could not be prepared. Please try setup again."
        )
    valid, message = environment_is_valid(venv_python, base_python)
    if not valid:
        raise RuntimeError("The environment could not be verified after setup.")
    print("  The environment is ready.")


def write_runtime_registry(
    layout: dict[str, Path], base_python: Path, *, development: bool = False
) -> None:
    registry_path = layout["runtimes_registry"]
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, Any] = {}
    if registry_path.is_file():
        try:
            loaded = json.loads(registry_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing = loaded
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                "The runtime information could not be read. "
                "No existing data was changed."
            ) from exc

    existing.update(
        {
            "schema_version": 1,
            "managed_by": "QuantVex Environment Setup CLI",
            "updated_at": datetime.now(UTC).isoformat(),
            "python": {
                "version": python_details(base_python)["version"],
                "path": str(base_python.relative_to(layout["root"])),
            },
            "uv": {
                "path": str(layout["uv"].relative_to(layout["root"])),
                "version": run([str(layout["uv"]), "--version"]).stdout.strip(),
            },
            "application_environment": str(
                layout["application_venv"].relative_to(layout["root"])
            ),
        }
    )
    if development:
        existing["development_environment"] = str(
            layout["dev_venv"].relative_to(layout["root"])
        )

    temporary = registry_path.with_suffix(registry_path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(existing, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(registry_path)


def ensure_layout_directories(
    layout: dict[str, Path], *, development: bool = False
) -> None:
    """Create required empty directories that source control cannot preserve."""
    required = [
        layout["application"] / "control_center" / "commands",
        layout["application"] / "control_center" / "installation",
        layout["application"] / "control_center" / "update",
        layout["application"] / "control_center" / "repair",
        layout["application"] / "control_center" / "diagnostics",
        layout["application"] / "control_center" / "setup",
        layout["environment"] / "manifests",
        layout["environment"] / "packages" / "cache",
        layout["environment"] / "packages" / "downloads",
        layout["environment"] / "recovery",
        layout["environment"] / "temp",
        layout["registration"],
    ]
    required.append(layout["root"] / "quantvex_mind")
    if development:
        required.append(layout["dev_root"] / "tmp")

    for directory in required:
        directory.mkdir(parents=True, exist_ok=True)


def setup(layout: dict[str, Path], *, development: bool = False) -> int:
    if development and not layout["dev_root"].is_dir():
        print("Development files are not available in this installation.")
        return 2
    ensure_layout_directories(layout, development=development)
    base_python = discover_base_python(layout["python_root"])
    if base_python is None:
        print(
            "Sorry, QuantVex could not find a required runtime. "
            "Please check your installation and try again."
        )
        return 2
    if not layout["uv"].is_file():
        print(
            "Sorry, a required setup component is missing. "
            "Please check your installation and try again."
        )
        return 2

    print("Preparing the QuantVex application...")
    ensure_environment(layout["uv"], base_python, layout["application_venv"])
    print("Application environment: Ready.")

    if development:
        print("\nPreparing the development environment...")
        ensure_environment(layout["uv"], base_python, layout["dev_venv"])
        dev_lock = layout["dev_root"] / "requirements-dev.lock"
        if dev_lock.is_file():
            dev_python = venv_python_path(layout["dev_venv"])
            cache_dir = layout["dev_root"] / "tmp" / "uv-cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            command_env = os.environ.copy()
            command_env["UV_CACHE_DIR"] = str(cache_dir)
            result = run(
                [
                    str(layout["uv"]),
                    "pip",
                    "sync",
                    "--python",
                    str(dev_python),
                    str(dev_lock),
                ],
                check=False,
                env=command_env,
            )
            if result.returncode:
                raise RuntimeError(
                    "Development tools could not be prepared. Please try setup again."
                )
            print("Development tools are ready.")

            git_metadata = layout["root"] / ".git"
            pre_commit = tool_executable_path(
                layout["dev_venv"]
                / ("Scripts" if platform_key()[0] == "windows" else "bin"),
                "pre-commit",
            )
            hook_config = layout["dev_root"] / ".pre-commit-config.yaml"
            if git_metadata.exists() and pre_commit.is_file() and hook_config.is_file():
                hook_cache = layout["dev_root"] / "tmp" / "pre-commit-cache"
                hook_cache.mkdir(parents=True, exist_ok=True)
                hook_env = os.environ.copy()
                hook_env["PRE_COMMIT_HOME"] = str(hook_cache)
                result = run(
                    [
                        str(pre_commit),
                        "install",
                        "--config",
                        str(hook_config),
                        "--install-hooks",
                    ],
                    check=False,
                    env=hook_env,
                    cwd=layout["root"],
                )
                if result.returncode:
                    raise RuntimeError(
                        "Development checks could not be prepared. "
                        "Please try setup again."
                    )
                print("Development checks are ready.")

    write_runtime_registry(layout, base_python, development=development)
    print("\nYou're all set! QuantVex setup is complete.")
    print("You can now run 'quantvex start' to talk with QuantVex.")
    return 0


def verify_application(layout: dict[str, Path]) -> int:
    """Verify application readiness without requiring development files/tools."""
    base_python = discover_base_python(layout["python_root"])
    checks = [
        ("Bundled Python runtime", base_python is not None),
        ("uv setup tool", layout["uv"].is_file()),
        ("Application CLI", (layout["control_center"] / "cli.py").is_file()),
        (
            "QuantVex prompt receiver",
            (layout["root"] / "quantvex_mind" / "quantvex.py").is_file(),
        ),
        (
            "Intent Advisor prompt receiver",
            (layout["root"] / "quantvex_mind" / "intent_advisor.py").is_file(),
        ),
    ]
    if base_python is not None:
        valid, _ = environment_is_valid(
            venv_python_path(layout["application_venv"]), base_python
        )
    else:
        valid = False
    checks.append(("Application environment", valid))

    print("\nQuantVex verification\n")
    for label, passed in checks:
        print(f"{'PASS' if passed else 'FAIL'}  {label}")

    failed = [label for label, passed in checks if not passed]
    if failed:
        print("\nVerification failed. Run 'quantvex setup' and verify again.")
        return 1
    print("\nApplication integrity verified. QuantVex is ready.")
    return 0


def run_tests(layout: dict[str, Path]) -> int:
    """Run the development test suite with its isolated Python environment."""
    if not layout["dev_root"].is_dir():
        print("The test command is available only in authorized development checkouts.")
        return 2

    dev_python = venv_python_path(layout["dev_venv"])
    pytest = tool_executable_path(
        layout["dev_venv"] / ("Scripts" if platform_key()[0] == "windows" else "bin"),
        "pytest",
    )
    if not dev_python.is_file() or not pytest.is_file():
        print(
            "The development environment is not ready yet.\n"
            "Run 'quantvex setup --development' and try again."
        )
        return 2

    print("Running QuantVex development tests...\n")
    result = run(
        [
            str(dev_python),
            "-m",
            "pytest",
            "-q",
            "--tb=no",
            str(layout["dev_root"] / "tests"),
        ],
        check=False,
        cwd=layout["root"],
    )
    failed = [
        line.split(" ", 1)[1].strip()
        for line in result.stdout.splitlines()
        if line.startswith("FAILED ")
    ]
    summary = next(
        (
            line.strip().strip("=").strip()
            for line in reversed(result.stdout.splitlines())
            if re.search(r"\b(in [0-9.]+s|no tests ran)\b", line)
            and re.search(r"\b(passed|failed|error|skipped)\b", line)
        ),
        "",
    )
    counts = re.findall(r"(\d+) (passed|failed|error|skipped)", summary)
    totals = {name: int(value) for value, name in counts}
    print(
        "Test results: "
        f"{totals.get('passed', 0)} passed, "
        f"{totals.get('failed', 0) + totals.get('error', 0)} failed"
    )
    if failed:
        print("\nFailed tests:")
        for name in failed:
            print(f"- {name}")
    if result.returncode == 0:
        print("\nAll development tests passed.")
    else:
        print("\nSome development tests failed.")
    return result.returncode


def start_quantvex(layout: dict[str, Path]) -> int:
    """Start the interactive console connected to the QuantVex prompt receiver."""
    if not layout["application_venv"].is_dir():
        print(
            "Sorry, QuantVex has not been set up yet.\n"
            "Please run the 'quantvex setup' command first, then try again."
        )
        return 2

    root = str(layout["root"])
    if root not in sys.path:
        sys.path.insert(0, root)

    try:
        from quantvex_mind.quantvex import receive_prompt
    except ImportError:
        print(
            "Sorry, QuantVex couldn't start right now. "
            "Please run 'quantvex verify' and try again.",
            file=sys.stderr,
        )
        return 1

    print("QuantVex is ready. You are connected to QuantVex.")
    print("Type /exit or /quit to end the session.\n")
    while True:
        try:
            prompt = input("You: ")
        except (EOFError, KeyboardInterrupt):
            print("\nQuantVex session ended.")
            return 0

        if prompt.strip().casefold() in {"/exit", "/quit"}:
            print("QuantVex session ended.")
            return 0
        if not prompt.strip():
            continue

        response = receive_prompt(prompt)
        print(f"Intent Advisor: {response}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="quantvex",
        description="Set up, check, or start QuantVex.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        choices=("setup", "status", "verify", "test", "start"),
        help="setup, inspect status, verify readiness, run tests, or start QuantVex",
    )
    parser.add_argument(
        "--development",
        action="store_true",
        help="also prepare development tools (use with setup)",
    )
    args = parser.parse_args(argv)
    layout = resolve_layout()

    if args.development and args.command != "setup":
        parser.error("--development can only be used with 'setup'")

    if args.command == "setup":
        try:
            return setup(layout, development=args.development)
        except (OSError, RuntimeError, subprocess.CalledProcessError):
            print(
                "Sorry, QuantVex setup couldn't be completed. Please try again. "
                "If the problem continues, check the diagnostic details.",
                file=sys.stderr,
            )
            return 1
    if args.command == "test":
        return run_tests(layout)
    if args.command == "start":
        return start_quantvex(layout)
    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "status":
        print_status(inspect(layout))
        return 0
    if args.command == "verify":
        return verify_application(layout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
