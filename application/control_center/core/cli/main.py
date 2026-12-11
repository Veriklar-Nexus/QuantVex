"""QuantVex control center.

The native launcher owns setup and environment recovery.
This CLI provides readiness checks, diagnostics, and application startup.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

CLI_FILE = Path(__file__).resolve()
ROOT = CLI_FILE.parents[4]
ENV = ROOT / "application" / "environment"
STATE_FILE = ENV / "state" / "environment.json"
MANIFEST_FILE = ENV / "manifests" / "bootstrap_manifest.json"
VERSION_FILE = ROOT / "application" / "control_center" / "app" / "version.json"
VALID_COMMANDS = ("help", "version", "setup", "status", "start", "doctor")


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


def check_locked_packages(lock: Path) -> tuple[bool, str]:
    """Check exact package pins needed by the current environment."""
    try:
        lines = lock.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return False, "The dependency lockfile cannot be read."
    for line in lines:
        requirement = line.strip()
        if not requirement or requirement.startswith("#") or requirement.startswith("-"):
            continue
        match = re.match(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)==([^\s;\[]+)", requirement)
        if not match:
            continue
        package, expected = match.groups()
        try:
            actual = metadata.version(package)
        except metadata.PackageNotFoundError:
            return False, f"Required package '{package}' is missing."
        if actual != expected:
            return False, f"Required package '{package}' has version {actual}; expected {expected}."
    return True, ""


def current_execution_environment() -> str:
    """Identify whether this Linux process is running inside WSL."""
    if platform.system().casefold() == "linux" and (
        os.environ.get("WSL_INTEROP")
        or (Path("/proc/version").is_file() and any(
            marker in Path("/proc/version").read_text(encoding="utf-8", errors="ignore").casefold()
            for marker in ("microsoft", "wsl")
        ))
    ):
        return "wsl"
    return "native"


def check_session_environment() -> tuple[bool, str]:
    """Fast, read-only startup guard; no subprocesses, package scans, or downloads."""
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8-sig"))
        if not isinstance(state, dict):
            return False, "Environment state must be a JSON object."
        registration = load_project_registration()
        manifest = load_manifest()
        version = load_version()
        system_info_path = ROOT / "data" / "registration" / "system_info.json"
        system_info = json.loads(system_info_path.read_text(encoding="utf-8-sig"))
        if not isinstance(system_info, dict):
            return False, "Saved system identification is invalid."
        system_data = system_info.get("data", {})
        if not isinstance(system_data, dict):
            return False, "Saved system identification is incomplete."
        expected_os = {"windows": "windows", "linux": "linux", "darwin": "macos"}.get(platform.system().casefold())
        system_info_valid = (
            system_info.get("schema_version") == 1
            and system_info.get("status") == "success"
            and system_info.get("stage") == "system_detection"
            and system_data.get("os") == expected_os
            and system_data.get("architecture") == platform_key().split("-", 1)[1]
            and system_data.get("platform") == platform_key()
            and system_data.get("execution_environment") == current_execution_environment()
        )
        locations = paths()
        lock = locations["lock"]
        lock_stat = lock.stat()
        packages_ready, packages_reason = check_locked_packages(lock)
        if not packages_ready:
            return False, packages_reason
        uv_available = locations["uv"].is_file()
        expected_venv = (ENV / ".venv").resolve()
        expected_base = (ENV / "python").resolve()
        actual_prefix = Path(sys.prefix).resolve()
        actual_base = Path(sys.base_prefix).resolve()

        valid = (
            state.get("schema_version") == 2
            and state.get("project_id") == registration["project_id"]
            and Path(state.get("project_root", "")).resolve() == ROOT.resolve()
            and Path(registration.get("project_location", "")).resolve() == ROOT.resolve()
            and uv_available
            and system_info_valid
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
    except (OSError, ValueError, KeyError, TypeError, AttributeError, json.JSONDecodeError):
        return False, "Project environment registration is missing, invalid, or outdated."


def run_setup() -> int:
    """Confirm that the native launcher completed the setup workflow."""
    ready, reason = check_session_environment()
    if not ready:
        experience("Setup could not verify the prepared environment.", good=False)
        print(f"      {reason}")
        print("      Run 'quantvex doctor' to identify the issue.")
        return 2
    experience("QuantVex is ready!", good=True)
    return 0


def inspect() -> tuple[list[tuple[str, bool, str]], dict | None]:
    checks: list[tuple[str, bool, str]] = []
    # Status and Start must share the same authoritative readiness gate.
    readiness_ok, readiness_reason = check_session_environment()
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
        checks.append(("Environment verification record", False, "Run quantvex setup."))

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

    checks.append((
        "Environment and pinned package readiness",
        readiness_ok,
        readiness_reason or "Environment identity and all locked package versions are verified.",
    ))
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
        experience("Sorry! QuantVex isn't set up yet.", good=False)
        print("What you can do: Run 'quantvex setup' to get it ready, then try again.")
    if environment_ready:
        experience("QuantVex is ready.", good=True)
        return 0
    return 2


def show_doctor() -> int:
    """Run full installation diagnostics without changing project files."""
    checks, state = inspect()
    registration_ok = False
    system_info_ok = False
    try:
        registration = load_project_registration()
        registration_ok = Path(registration.get("project_location", "")).resolve() == ROOT.resolve()
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        registration = None
    checks.append(("Project registration and location", registration_ok,
                   str(ROOT / "data" / "registration" / "registration.json")))

    try:
        system_info_path = ROOT / "data" / "registration" / "system_info.json"
        system_info = json.loads(system_info_path.read_text(encoding="utf-8-sig"))
        data = system_info.get("data", {})
        expected_os = {"windows": "windows", "linux": "linux", "darwin": "macos"}.get(platform.system().casefold())
        expected_environment = current_execution_environment()
        system_info_ok = (
            system_info.get("schema_version") == 1
            and system_info.get("status") == "success"
            and system_info.get("stage") == "system_detection"
            and data.get("os") == expected_os
            and data.get("architecture") == platform_key().split("-", 1)[1]
            and data.get("execution_environment") == expected_environment
            and data.get("platform") == platform_key()
        )
        checks.append(("Saved system identification", system_info_ok, str(system_info_path)))
    except (OSError, ValueError, TypeError, AttributeError, json.JSONDecodeError):
        checks.append(("Saved system identification", False, "System information is missing or invalid."))

    mind_entry = ROOT / "quantvex_mind" / "quantvex.py"
    checks.append(("QuantVex application entry point", mind_entry.is_file(), str(mind_entry)))

    locations = paths()
    locked_packages_ok, locked_packages_detail = check_locked_packages(locations["lock"])
    checks.append(("Pinned package versions", locked_packages_ok,
                   locked_packages_detail or str(locations["lock"])))
    if locations["python"].is_file() and locations["uv"].is_file():
        package_check = run_command(
            [str(locations["uv"]), "pip", "check", "--python", str(locations["python"])],
            create_local_paths=False,
        )
        checks.append(("Installed package consistency", package_check.returncode == 0,
                       package_check.stdout.strip() or package_check.stderr.strip() or "uv pip check"))
    else:
        checks.append(("Installed package consistency", False,
                       "Project Python or project-local uv is unavailable."))

    print("\nQuantVex Doctor - Full diagnostics\n")
    for label, passed, detail in checks:
        experience(f"{label}: {'Passed' if passed else 'Failed'}", good=passed)
        if not passed:
            print(f"      {detail}")
    if all(item[1] for item in checks):
        experience("No installation issues were found.", good=True)
        return 0
    print()
    if not registration_ok or not system_info_ok:
        print("What you can do: Run 'quantvex setup' to register and prepare this project.")
    else:
        print("What you can do: Run 'quantvex setup' to rebuild or synchronize the project environment.")
    return 2


def start_quantvex() -> int:
    ready, reason = check_session_environment()
    if not ready:
        experience("QuantVex needs attention before it can start.", good=False)
        print(f"      {reason}")
        print("What you can do: Run 'quantvex doctor' to diagnose the issue.")
        return 2
    mind = ROOT / "quantvex_mind" / "quantvex.py"
    if not mind.is_file():
        experience("QuantVex needs attention before it can start.", good=False)
        print("      The QuantVex application entry point is missing.")
        print("What you can do: Run 'quantvex doctor' to diagnose the issue.")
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
        print("Hey! QuantVex is already set up.")
        print("✓ Let's get to work!")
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
            """QuantVex - Local-first Multi-Agent AI Platform
Welcome! I'm QuantVex. I'll help you get started.

Getting Started:
  Run 'quantvex setup' to prepare your environment.

Usage:
  quantvex <command>

Available Commands:
  quantvex help       Show available commands and usage.
  quantvex version    Show the installed QuantVex version.
  quantvex setup      Prepare or repair the project environment.
  quantvex status     Show current environment readiness.
  quantvex start      Start QuantVex.
  quantvex doctor     Run detailed system and environment diagnostics.
"""
        )
        return 0
    if args.command == "version":
        return show_version()
    if args.command == "setup":
        return run_setup()
    if args.command == "status":
        return show_status()
    if args.command == "doctor":
        return show_doctor()
    if args.command == "start":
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
