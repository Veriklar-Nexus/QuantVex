"""QuantVex control center.

The native bootstrap creates the first project-local Python environment.
This CLI owns normal dependency synchronization and system status.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

CLI_FILE = Path(__file__).resolve()
ROOT = CLI_FILE.parents[4]
ENV = ROOT / "application" / "environment"
STATE_FILE = ENV / "state" / "environment.json"
MANIFEST_FILE = ENV / "manifests" / "bootstrap_manifest.json"
VERSION_FILE = ROOT / "application" / "control_center" / "app" / "version.json"
VALID_COMMANDS = ("help", "version", "awaken", "status")


def experience(message: str = "", *, good: bool | None = None) -> None:
    marker = "[OK]" if good is True else "[!]" if good is False else "   "
    print(f"{marker} {message}" if message else "")


def write_setup_error(component: str, exc: BaseException) -> None:
    """Keep full diagnostics in a project-local log; never print machine paths."""
    log_dir = ROOT / "data" / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / f"setup-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.log"
        import traceback
        details = (
            f"Timestamp: {datetime.now(UTC).isoformat()}\n"
            f"Component: {component}\n"
            f"Error: {type(exc).__name__}: {exc}\n"
            f"Traceback:\n{''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))}"
        )
        log_file.write_text(details, encoding="utf-8")
    except OSError:
        print("Warning: unable to write the QuantVex setup diagnostic log.", file=sys.stderr)


def load_manifest() -> dict:
    with MANIFEST_FILE.open("r", encoding="utf-8-sig") as stream:
        manifest = json.load(stream)
    if not isinstance(manifest, dict) or not manifest.get("python_version") or not manifest.get("uv_version"):
        raise ValueError("The pinned environment manifest is incomplete.")
    return manifest


def load_version() -> dict:
    """Load the product version metadata shipped with this installation."""
    with VERSION_FILE.open("r", encoding="utf-8-sig") as stream:
        version = json.load(stream)
    required = ("product", "version", "release_stage", "channel")
    if not isinstance(version, dict) or any(not version.get(key) for key in required):
        raise ValueError("The QuantVex version metadata is incomplete.")
    return version


def show_version() -> int:
    """Display only the product version shipped with this installation."""
    try:
        version = load_version()
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        experience(f"Unable to read QuantVex version metadata: {exc}", good=False)
        return 2

    print(f"Version:       {version['version']}")
    print(f"Release stage: {version['release_stage']}")
    print(f"Channel:       {version['channel']}")
    return 0


def local_uv_environment(*, create_directories: bool = True) -> dict[str, str]:
    """Return child-process settings that keep uv state inside this checkout."""
    cache = ENV / "packages" / "cache"
    python_cache = ENV / "packages" / "python-cache"
    python_root = ENV / "python"
    tools = ENV / "tools" / "uv"
    temp = ENV / "temp"
    xdg = ENV / "xdg"
    paths = (cache, python_cache, python_root, tools, temp, xdg / "config", xdg / "data")
    if create_directories:
        for path in paths:
            path.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update({
        "UV_CACHE_DIR": str(cache),
        "UV_PYTHON_CACHE_DIR": str(python_cache),
        "UV_PYTHON_INSTALL_DIR": str(python_root),
        "UV_PYTHON_BIN_DIR": str(tools / "python-bin"),
        "UV_PYTHON_INSTALL_BIN": "0",
        "UV_PYTHON_INSTALL_REGISTRY": "0",
        "UV_PYTHON_NO_REGISTRY": "1",
        "UV_PYTHON_PREFERENCE": "only-managed",
        "UV_NO_CONFIG": "1",
        "UV_NO_SYSTEM_CONFIG": "1",
        "UV_NO_PROGRESS": "1",
        "XDG_CACHE_HOME": str(cache),
        "XDG_CONFIG_HOME": str(xdg / "config"),
        "XDG_DATA_HOME": str(xdg / "data"),
        "TMPDIR": str(temp),
        "TMP": str(temp),
        "TEMP": str(temp),
    })
    return env


def paths() -> dict[str, Path]:
    windows = platform.system().casefold() == "windows"
    scripts = "Scripts" if windows else "bin"
    python_name = "python.exe" if windows else "python"
    uv_name = "uv.exe" if windows else "uv"
    return {
        "python": ENV / ".venv" / scripts / python_name,
        "uv": ENV / "tools" / "uv" / uv_name,
        "lock": ENV / "manifests" / "application-requirements.lock",
    }


def run_command(
    command: list[str], *, create_local_paths: bool = True
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, cwd=ROOT, text=True, capture_output=True, check=False,
        env=local_uv_environment(create_directories=create_local_paths),
    )


def platform_key() -> str:
    system = platform.system().casefold()
    machine = platform.machine().casefold()
    aliases = {"amd64": "x86_64", "x64": "x86_64", "aarch64": "arm64"}
    machine = aliases.get(machine, machine)
    systems = {"windows": "windows", "linux": "linux", "darwin": "macos"}
    return f"{systems.get(system, system)}-{machine}"


def load_project_registration() -> dict:
    registration_path = ROOT / "data" / "registration" / "registration.json"
    with registration_path.open("r", encoding="utf-8-sig") as stream:
        registration = json.load(stream)
    if not isinstance(registration, dict):
        raise ValueError("Project registration must be a JSON object.")
    project_id = registration.get("project_id")
    project_location = registration.get("project_location")
    try:
        uuid.UUID(project_id)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Project registration UUID is invalid.") from exc
    if registration.get("schema_version") != 1 or not isinstance(project_location, str) or not project_location:
        raise ValueError("Project registration is invalid.")
    if Path(project_location).resolve() != ROOT.resolve():
        raise ValueError("Project registration belongs to a different project location.")
    return registration


def write_state(manifest: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    registration = load_project_registration()
    lock = paths()["lock"]
    lock_stat = lock.stat()
    version = load_version()
    state = {
        "schema_version": 2,
        "project_id": registration["project_id"],
        "product_version": version["version"],
        "lockfile_size": lock_stat.st_size,
        "lockfile_mtime": int(lock_stat.st_mtime),
        "project_root": str(ROOT),
        "platform": platform_key(),
        "python_version": manifest["python_version"],
        "uv_version": manifest["uv_version"],
        "venv": "application/environment/.venv",
        "lockfile": "application/environment/manifests/application-requirements.lock",
        "verified_at_utc": datetime.now(UTC).isoformat(),
    }
    temporary = STATE_FILE.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    temporary.replace(STATE_FILE)


def check_session_environment() -> tuple[bool, str]:
    """Fast, read-only startup guard; no subprocesses, package scans, or downloads."""
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8-sig"))
        if not isinstance(state, dict):
            return False, "Environment state must be a JSON object."
        registration = load_project_registration()
        manifest = load_manifest()
        version = load_version()
        lock = paths()["lock"]
        lock_stat = lock.stat()
        expected_venv = (ENV / ".venv").resolve()
        expected_base = (ENV / "python").resolve()
        actual_prefix = Path(sys.prefix).resolve()
        actual_base = Path(sys.base_prefix).resolve()

        valid = (
            state.get("schema_version") == 2
            and state.get("project_id") == registration["project_id"]
            and state.get("project_root") == str(ROOT)
            and registration.get("project_location") == str(ROOT)
            and state.get("platform") == platform_key()
            and state.get("product_version") == version.get("version")
            and state.get("python_version") == manifest.get("python_version")
            and state.get("uv_version") == manifest.get("uv_version")
            and state.get("venv") == "application/environment/.venv"
            and state.get("lockfile") == "application/environment/manifests/application-requirements.lock"
            and state.get("lockfile_size") == lock_stat.st_size
            and state.get("lockfile_mtime") == int(lock_stat.st_mtime)
            and actual_prefix == expected_venv
            and actual_base.is_relative_to(expected_base)
            and f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}" == manifest.get("python_version")
        )
        return (True, "") if valid else (False, "Project environment identity or pinned configuration has changed.")
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return False, "Project environment registration is missing, invalid, or outdated."


def run_setup() -> int:
    """Synchronize an existing environment; native bootstrap handles first install."""
    locations = paths()
    python, uv, lock = locations["python"], locations["uv"], locations["lock"]

    if not python.is_file():
        experience("The project Python environment does not exist yet.", good=False)
        print("      Run the native first-time bootstrap through the QuantVex launcher.")
        return 2
    if not uv.is_file():
        experience("The project-local uv tool is missing; environment recovery is required.", good=False)
        return 2
    if not lock.is_file():
        write_setup_error("\\application\\environment\\manifests\\application-requirements.lock",
                          FileNotFoundError("Pinned dependency lockfile is missing."))
        print("Sorry, there was an issue in \\application\\environment\\manifests\\application-requirements.lock.")
        print("Detailed error information has been saved to the QuantVex setup log.")
        return 2

    try:
        manifest = load_manifest()
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        write_setup_error("\\application\\environment\\manifests\\bootstrap_manifest.json", exc)
        print("Sorry, there was an issue in \\application\\environment\\manifests\\bootstrap_manifest.json.")
        print("Detailed error information has been saved to the QuantVex setup log.")
        return 2

    expected_python = str(manifest["python_version"])
    probe = run_command([str(python), "-B", "-c", "import platform; print(platform.python_version())"])
    if probe.returncode or probe.stdout.strip() != expected_python:
        experience("The existing virtual environment is invalid or uses the wrong Python version.", good=False)
        print("      A first-stage environment recovery is required.")
        return 2

    uv_probe = run_command([str(uv), "--version"])
    expected_uv = f"uv {manifest['uv_version']}"
    if uv_probe.returncode or not uv_probe.stdout.strip().startswith(expected_uv):
        experience("The project-local uv version does not match the pinned manifest.", good=False)
        return 2

    sync = run_command([str(uv), "pip", "sync", "--python", str(python), str(lock)])
    if sync.returncode:
        write_setup_error("\\application\\environment\\manifests\\application-requirements.lock",
                          RuntimeError(f"Dependency synchronization failed (exit {sync.returncode}).\\nSTDOUT:\\n{sync.stdout}\\nSTDERR:\\n{sync.stderr}"))
        print("Sorry, there was an issue in \\application\\environment\\manifests\\application-requirements.lock.", file=sys.stderr)
        print("Detailed error information has been saved to the QuantVex setup log.", file=sys.stderr)
        return sync.returncode

    write_state(manifest)
    print("\nWow! QuantVex Minds are awake!", flush=True)
    return 0


def inspect() -> tuple[list[tuple[str, bool, str]], dict | None]:
    checks: list[tuple[str, bool, str]] = []
    try:
        manifest = load_manifest()
        checks.append(("Pinned environment manifest", True, str(MANIFEST_FILE)))
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        manifest = None
        checks.append(("Pinned environment manifest", False, str(exc)))

    locations = paths()
    checks.append(("Project virtual environment", locations["python"].is_file(), str(locations["python"])))
    checks.append(("Project-local uv", locations["uv"].is_file(), str(locations["uv"])))
    checks.append(("Dependency lockfile", locations["lock"].is_file(), str(locations["lock"])))

    state = None
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8-sig"))
        if not isinstance(state, dict):
            raise ValueError("Environment state must be a JSON object.")
        registration = load_project_registration()
        lock_stat = locations["lock"].stat()
        version = load_version()
        state_ok = bool(manifest) and state.get("schema_version") == 2 and state.get("project_id") == registration.get("project_id") and state.get("product_version") == version.get("version") and state.get("lockfile_size") == lock_stat.st_size and state.get("lockfile_mtime") == int(lock_stat.st_mtime) and Path(state.get("project_root", "")).resolve() == ROOT.resolve() and (
            state.get("platform") == platform_key()
            and state.get("python_version") == manifest.get("python_version")
            and state.get("uv_version") == manifest.get("uv_version")
            and state.get("venv") == "application/environment/.venv"
            and state.get("lockfile") == "application/environment/manifests/application-requirements.lock"
        )
        checks.append(("Environment verification record", state_ok, str(STATE_FILE)))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        checks.append(("Environment verification record", False, "Run quantvex awaken."))

    if locations["python"].is_file():
        probe = run_command([str(locations["python"]), "-B", "-c", "import platform; print(platform.python_version())"], create_local_paths=False)
        expected = manifest.get("python_version") if manifest else None
        actual = probe.stdout.strip()
        checks.append(("Python runtime version", probe.returncode == 0 and actual == expected,
                       f"Expected {expected}; found {actual}"))
    else:
        checks.append(("Python runtime version", False, "Project virtual environment Python is missing."))

    if locations["uv"].is_file():
        expected_uv = f"uv {manifest.get('uv_version')}" if manifest else None
        uv_probe = run_command([str(locations["uv"]), "--version"], create_local_paths=False)
        actual_uv = uv_probe.stdout.strip()
        checks.append(("Pinned uv version", uv_probe.returncode == 0 and actual_uv.startswith(expected_uv or "\0"),
                       f"Expected {expected_uv}; found {actual_uv}"))
    else:
        checks.append(("Pinned uv version", False, "Project-local uv is missing."))

    return checks, state


def show_status() -> int:
    checks, state = inspect()
    heading = "System status"
    print(f"\nQuantVex - {heading}\n")
    for label, passed, detail in checks:
        experience(f"{label}: {'Verified' if passed else 'Needs attention'}", good=passed)
        if not passed:
            print(f"      {detail}")
    environment_ready = all(item[1] for item in checks)
    print()
    if environment_ready:
        experience("Environment is ready.", good=True)
        if state:
            print(f"      Python: {state.get('python_version', 'unknown')}")
            print(f"      uv: {state.get('uv_version', 'unknown')}")
    else:
        experience("Oh! Sorry, QuantVex Minds are sleeping.", good=False)
        print("What you can do: Run 'quantvex awaken' to bring them to life.")
    if environment_ready:
        experience("QuantVex is ready.", good=True)
        return 0
    return 0


def start_quantvex() -> int:
    ready, reason = check_session_environment()
    if not ready:
        experience("The project environment needs attention before this session can start.", good=False)
        print("      Run 'quantvex awaken' to repair this project's environment.")
        return 2
    mind = ROOT / "quantvex_mind" / "quantvex.py"
    if not mind.is_file():
        experience("The CLI is running, but the QuantVex Mind component is not present in this local checkout.", good=False)
        print("      The application module must be implemented or restored before an interactive session can start.")
        return 2
    python = paths()["python"]
    code = (
        "import sys; sys.path.insert(0, " + repr(str(ROOT)) + "); "
        "from quantvex_mind.quantvex import receive_prompt; "
        "print('QuantVex Mind is ready. Type /exit to finish.'); "
        "exec(\"while True:\\n try: p=input('You: ')\\n except (EOFError, KeyboardInterrupt): break\\n if p.strip().casefold() in {'/exit','/quit'}: break\\n if p.strip(): print('Intent Advisor:', receive_prompt(p))\")"
    )
    return subprocess.run([str(python), "-B", "-c", code], cwd=ROOT, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    command_args = list(sys.argv[1:] if argv is None else argv)
    if command_args in (["--check-awake"], ["--check-session-ready"]):
        ready, reason = check_session_environment()
        if not ready:
            if command_args == ["--check-session-ready"]:
                print(reason, file=sys.stderr)
            return 1
        if command_args == ["--check-session-ready"]:
            return 0
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print("✓ QuantVex is already awake!")
        print("Hey! I'm already awake. Everything is perfect, and my nervous system is healthy.")
        print("Let's get to work!")
        return 0

    if command_args and command_args[0] not in set(VALID_COMMANDS) | {"--help", "-h"}:
        message = "Oops! I couldn't recognize that command."
        help_message = "What you can do: Run 'quantvex help' to explore the available commands."
        print(message, file=sys.stderr)
        print(help_message, file=sys.stderr)
        return 2

    if command_args in (["--help"], ["-h"]):
        command_args = ["help"]

    parser = argparse.ArgumentParser(
        prog="quantvex",
        description="Prepare and inspect QuantVex.",
    )
    parser.add_argument(
        "command", nargs="?", default="help",
        choices=VALID_COMMANDS,
    )
    args = parser.parse_args(command_args)
    if args.command == "help":
        print(
            """QuantVex - Local-first Multi-Minds AI Platform
Welcome! Let's explore my minds and how to work with them.

Getting started:
  Run 'quantvex awaken' to bring my minds to life.
  Use 'quantvex status' to check that my home is ready.

Usage:
  quantvex <command>

Available commands:
  quantvex help          Show available commands.
  quantvex version       Show the installed product version.
  quantvex awaken        Awaken the QuantVex Minds.
  quantvex status        Show current system status.
"""
        )
        return 0
    if args.command == "version":
        return show_version()
    if args.command == "awaken":
        return run_setup()
    if args.command == "status":
        return show_status()
    if args.command == "start":
        checks, _ = inspect()
        if not all(item[1] for item in checks):
            experience("QuantVex Minds are sleeping. What you can do: Run 'quantvex awaken' to bring them to life.", good=False)
            return 2
        return start_quantvex()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001 - final CLI boundary must log unexpected failures safely.
        write_setup_error("\\application\\control_center\\core\\cli\\main.py", exc)
        print("Sorry, there was an issue in \\application\\control_center\\core\\cli\\main.py.", file=sys.stderr)
        print("Detailed error information has been saved to the QuantVex setup log.", file=sys.stderr)
        raise SystemExit(1)
