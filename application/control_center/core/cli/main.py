"""QuantVex control center.

The native launcher owns setup and environment recovery.
This CLI provides readiness checks, diagnostics, and application startup.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

# Keep CLI symbols and user text portable across Windows console code pages.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

CLI_FILE = Path(__file__).resolve()
ROOT = CLI_FILE.parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from application.control_center.validation.validators import (  # noqa: E402
    validate_environment_manifest,
    validate_environment_state,
    validate_locked_packages,
    validate_project_registration,
    validate_system_info,
)

ENV = ROOT / "application" / "environment"
STATE_FILE = ENV / "state" / "environment.json"
MANIFEST_FILE = ENV / "manifests" / "bootstrap_manifest.json"
VERSION_FILE = ROOT / "application" / "control_center" / "app" / "version.json"
VALID_COMMANDS = ("help", "version", "setup", "status", "start", "doctor", "update")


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
    valid, manifest, reason = validate_environment_manifest(MANIFEST_FILE)
    if not valid or manifest is None:
        raise ValueError(reason)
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
    valid, registration, reason = validate_project_registration(registration_path, ROOT)
    if not valid or registration is None:
        raise ValueError(reason)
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
    """Compatibility wrapper around the reusable package-pin validator."""
    return validate_locked_packages(lock)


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
    """Run the read-only basic environment validators without changing project files."""
    try:
        registration = load_project_registration()
        manifest = load_manifest()
        version = load_version()
        system_info_path = ROOT / "data" / "registration" / "system_info.json"
        expected_os = {"windows": "windows", "linux": "linux", "darwin": "macos"}.get(platform.system().casefold())
        system_info_valid, _, system_info_reason = validate_system_info(
            system_info_path,
            expected_os=expected_os or "",
            expected_architecture=platform_key().split("-", 1)[1],
            expected_platform=platform_key(),
            expected_execution_environment=current_execution_environment(),
        )
        if not system_info_valid:
            return False, system_info_reason
        locations = paths()
        lock = locations["lock"]
        lock_stat = lock.stat()
        packages_ready, packages_reason = check_locked_packages(lock)
        if not packages_ready:
            return False, packages_reason
        uv_available = locations["uv"].is_file()
        if not uv_available:
            return False, "Project-local uv is missing."
        uv_probe = run_command([str(locations["uv"]), "--version"], create_local_paths=False)
        expected_uv = f"uv {manifest['uv_version']}"
        if uv_probe.returncode != 0 or not uv_probe.stdout.strip().startswith(expected_uv):
            return False, f"Project-local uv does not match its pinned version ({expected_uv})."
        expected_venv = (ENV / ".venv").resolve()
        expected_base = (ENV / "python").resolve()
        actual_prefix = Path(sys.prefix).resolve()
        actual_base = Path(sys.base_prefix).resolve()
        state_valid, _, state_reason = validate_environment_state(
            STATE_FILE,
            expected_project_id=registration["project_id"],
            project_root=ROOT,
            expected_platform=platform_key(),
            expected_product_version=version["version"],
            expected_python_version=manifest["python_version"],
            expected_uv_version=manifest["uv_version"],
            lock_path=lock,
            expected_venv="application/environment/.venv",
            expected_lockfile="application/environment/manifests/application-requirements.lock",
        )

        valid = (
            state_valid
            and uv_available
            and actual_prefix == expected_venv
            and actual_base.is_relative_to(expected_base)
            and f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}" == manifest.get("python_version")
        )
        if not valid:
            return False, state_reason or "Project environment identity or pinned configuration has changed."
        package_check = run_command(
            [str(locations["uv"]), "pip", "check", "--python", str(locations["python"])],
            create_local_paths=False,
        )
        if package_check.returncode != 0:
            detail = package_check.stdout.strip() or package_check.stderr.strip()
            return False, detail or "Installed package consistency check failed."
        return True, ""
    except (OSError, ValueError, KeyError, TypeError, AttributeError, json.JSONDecodeError):
        return False, "Project environment registration is missing, invalid, or outdated."


def run_setup() -> int:
    """Confirm that the native launcher completed the setup workflow."""
    ready, reason = check_session_environment()
    if not ready:
        experience("Setup could not verify the prepared environment.", good=False)
        print(f"      {reason}")
        print("      Review the message above and retry 'quantvex setup'.")
        return 2
    print()
    print("Wow! QuantVex is ready!")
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

    try:
        load_project_registration()
        checks.append(("Project registration", True, "Project registration is valid."))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        checks.append(("Project registration", False, "Project registration is missing, invalid, or belongs to another location."))

    system_info_path = ROOT / "data" / "registration" / "system_info.json"
    expected_os = {"windows": "windows", "linux": "linux", "darwin": "macos"}.get(platform.system().casefold())
    system_info_ok, _, system_info_reason = validate_system_info(
        system_info_path,
        expected_os=expected_os or "",
        expected_architecture=platform_key().split("-", 1)[1],
        expected_platform=platform_key(),
        expected_execution_environment=current_execution_environment(),
    )
    checks.append(("Saved system identification", system_info_ok, system_info_reason or "Saved host identification is valid."))

    locations = paths()
    checks.append(("Project virtual environment", locations["python"].is_file(), str(locations["python"])))
    checks.append(("Project-local uv", locations["uv"].is_file(), str(locations["uv"])))
    checks.append(("Dependency lockfile", locations["lock"].is_file(), str(locations["lock"])))

    # Run package validators independently of registration and host-identity checks.
    # A failure in either must not suppress other safe post-Setup diagnostics.
    if locations["lock"].is_file():
        packages_ready, packages_reason = check_locked_packages(locations["lock"])
        checks.append(("Pinned package versions", packages_ready, packages_reason or "Installed packages match the lockfile."))

    if locations["uv"].is_file() and locations["python"].is_file():
        package_check = run_command(
            [str(locations["uv"]), "pip", "check", "--python", str(locations["python"])],
            create_local_paths=False,
        )
        package_detail = package_check.stdout.strip() or package_check.stderr.strip()
        checks.append(("Installed package consistency", package_check.returncode == 0,
                       package_detail or "Installed dependencies are consistent."))

    state = None
    try:
        registration = load_project_registration()
        version = load_version()
        state_ok, state, state_reason = validate_environment_state(
            STATE_FILE,
            expected_project_id=registration["project_id"],
            project_root=ROOT,
            expected_platform=platform_key(),
            expected_product_version=version["version"],
            expected_python_version=manifest["python_version"] if manifest else "",
            expected_uv_version=manifest["uv_version"] if manifest else "",
            lock_path=locations["lock"],
            expected_venv="application/environment/.venv",
            expected_lockfile="application/environment/manifests/application-requirements.lock",
        )
        checks.append(("Environment verification record", state_ok, state_reason or str(STATE_FILE)))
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
    """Run every currently registered post-Setup diagnostic check."""
    checks, _ = inspect()
    failures = [(label, detail) for label, passed, detail in checks if not passed]
    if not failures:
        print("✓ Setup")
        print()
        print("All good! No issues found.")
        return 0

    issue_messages: list[str] = []
    for label, detail in failures:
        if label == "Environment and pinned package readiness":
            continue
        if label == "Project registration":
            message = "Project registration is missing, invalid, or belongs to another location."
        elif label == "Saved system identification":
            message = "Saved system identification is missing, invalid, or does not match this host."
        elif label == "Pinned environment manifest":
            message = "The pinned environment configuration is missing or invalid."
        elif label in ("Project virtual environment", "Python runtime version"):
            message = "The project Python environment is missing or does not match its pinned version."
        elif label in ("Project-local uv", "Pinned uv version"):
            message = "The project-local uv tool is missing or does not match its pinned version."
        elif label == "Dependency lockfile":
            message = "The dependency lockfile is missing or inaccessible."
        elif label == "Environment verification record":
            message = "The environment verification record is missing or no longer matches this project."
        elif label == "Pinned package versions":
            message = detail.strip().splitlines()[0] if detail.strip() else "Installed packages do not match the pinned versions."
        elif label == "Installed package consistency":
            message = "Installed dependencies are inconsistent."
        else:
            message = "A Setup validation failed."
        if message not in issue_messages:
            issue_messages.append(message)

    if not issue_messages:
        readiness = next((detail for label, passed, detail in checks
                          if label == "Environment and pinned package readiness" and not passed), "")
        issue_messages.append(readiness.strip().splitlines()[0] if readiness.strip() else
                              "The prepared environment does not match the required configuration.")

    print("✗ Setup")
    for message in issue_messages:
        print(f"  - {message}")
    print()
    print("What you can do: Run 'quantvex setup' to repair the project environment.")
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


def _clear_update_selection() -> None:
    """Remove the temporary channel menu from an interactive terminal."""
    if sys.stdout.isatty():
        # Return to column 1, move from the prompt to the heading, then clear only the menu.
        sys.stdout.write("\r\x1b[4A\x1b[J")
        sys.stdout.flush()


def _check_main_updates() -> int:
    """Compare the installed developer checkout with the official Main commit."""
    if not (ROOT / "dev").is_dir():
        print("Main update checks are available only in developer installations (dev/ directory required).")
        return 2

    try:
        from application.control_center.update.main_checker import MainCheckError
        from application.control_center.update.orchestrator import check_for_main_updates

        result = check_for_main_updates(ROOT).main
    except MainCheckError as exc:
        experience(f"Could not check the QuantVex Main channel: {exc}", good=False)
        return 2
    except (OSError, ValueError, TypeError) as exc:
        experience(f"Unable to check the QuantVex Main channel: {exc}", good=False)
        return 2

    if result.status == "current":
        print("Great! Your QuantVex is up to date.")
        return 0
    if result.status != "available":
        experience("The Main checker returned an unexpected result.", good=False)
        return 2

    print("New QuantVex update available!")
    print("Press 1 to confirm update or Esc to exit.")
    print("Choose option: ", end="", flush=True)
    try:
        while True:
            choice = _read_update_selection_key()
            if choice in ("", "\r", "\n"):
                continue
            if choice == "1":
                from application.control_center.update.main_download_manager import MainDownloadError
                from application.control_center.update.update_installer import UpdateInstallError
                from application.control_center.update.post_update_verifier import PostUpdateVerificationError
                from application.control_center.update.orchestrator import run_main_update

                print("\nDownloading and verifying the selected Main commit...")
                try:
                    update = run_main_update(result, ROOT)
                except (MainDownloadError, UpdateInstallError, PostUpdateVerificationError) as exc:
                    experience(f"Main update could not be completed: {exc}", good=False)
                    return 2
                print("QuantVex Main update completed!")
                print(f"Commit: {update.installed.commit[:12]}")
                print(f"Files updated: {update.installed.installed_files}")
                print(f"Local changes preserved: {len(update.installed.preserved_local_files)}")
                print(f"Python: {update.verification.python_version}")
                print(f"uv: {update.verification.uv_version}")
                print("Environment verification: passed")
                print("Note: backup and automatic rollback are not enabled yet.")
                return 0
            if choice == "\x1b":
                return 0
    except (EOFError, KeyboardInterrupt):
        return 0


def _read_update_selection_key() -> str:
    """Read one key immediately, without requiring Enter on an interactive terminal."""
    if not sys.stdin.isatty():
        return input().strip()

    if platform.system().casefold() == "windows":
        import msvcrt

        key = msvcrt.getwch()
        if key in ("\x00", "\xe0"):
            msvcrt.getwch()  # Consume the second byte of an extended key.
            return ""
        return key

    import termios
    import tty

    stdin_fd = sys.stdin.fileno()
    previous_settings = termios.tcgetattr(stdin_fd)
    try:
        tty.setraw(stdin_fd)
        return sys.stdin.read(1)
    finally:
        termios.tcsetattr(stdin_fd, termios.TCSADRAIN, previous_settings)


def _select_update_channel() -> str | None:
    """Ask for a channel on every bare update invocation."""
    print("Choose an update channel:")
    print("  1. Release  - Official published releases")
    print("  2. Main     - Latest commit (Recommended for developers only)")
    print("  Press Esc to Exit")
    print("Select channel [1/2]: ", end="", flush=True)
    try:
        while True:
            choice = _read_update_selection_key()
            if choice in ("", "\r", "\n"):
                continue
            if choice in ("1", "2", "\x1b"):
                break
            print("\nInvalid selection. Choose 1, 2, or press Esc: ", end="", flush=True)
    except (EOFError, KeyboardInterrupt):
        _clear_update_selection()
        print("Update cancelled. Nothing was changed.")
        return None

    _clear_update_selection()
    if choice == "1":
        return "stable"
    if choice == "2":
        return "main"
    print("Update cancelled. Nothing was changed.")
    return None


def _check_stable_updates() -> int:
    try:
        from application.control_center.update.release_checker import (
            ReleaseCheckError,
            check_available_releases,
        )
        version = load_version()
        catalog = check_available_releases(version["version"])
        releases = catalog.releases
    except ReleaseCheckError as exc:
        experience(f"Could not check for QuantVex releases: {exc}", good=False)
        return 2
    except (OSError, ValueError, KeyError, TypeError) as exc:
        experience(f"Unable to check for QuantVex releases: {exc}", good=False)
        return 2

    if not releases:
        if catalog.has_published_releases:
            print("Great! Your QuantVex is up to date.")
        else:
            print("No QuantVex releases are available yet.")
        return 0

    current_stage = str(version["release_stage"]).replace("-", " ").title()
    print("New QuantVex release available!")
    print(f"Current: {version['version']} ({current_stage})")
    print("Available releases:")
    for index, release in enumerate(releases, start=1):
        result = release.result
        print(f"  {index}) {result.tag_name} ({release.stage})")
    print("Press Esc to Exit")
    print(f"Choose release [1/{len(releases)}]: ", end="", flush=True)

    try:
        while True:
            choice = _read_update_selection_key()
            if choice in ("", "\\r", "\\n"):
                continue
            if choice == "\\x1b":
                print("\\nUpdate cancelled. Nothing was changed.")
                return 0
            if choice.isdigit() and 1 <= int(choice) <= len(releases):
                selected = releases[int(choice) - 1].result
                print(f"\\nSelected release: {selected.tag_name}")
                print("The update installation workflow is not implemented yet.")
                return 0
            print(f"\\nInvalid selection. Choose 1-{len(releases)}, or press Esc: ", end="", flush=True)
    except (EOFError, KeyboardInterrupt):
        print("\\nUpdate cancelled. Nothing was changed.")
        return 0


def handle_update(command_args: list[str]) -> int:
    """Select a channel interactively and run its read-only version check."""
    if command_args:
        print("Usage: quantvex update")
        print("Choose Stable or Main from the interactive channel menu.")
        return 2

    channel = _select_update_channel()
    if channel is None:
        return 0
    if channel == "invalid":
        return 2
    if channel == "main":
        if not (ROOT / "dev").is_dir():
            print("Main updates are available only in developer installations (dev/ directory required).")
            return 2
        return _check_main_updates()
    return _check_stable_updates()


def main(argv: list[str] | None = None) -> int:
    command_args = list(sys.argv[1:] if argv is None else argv)
    if command_args and command_args[0] == "update":
        return handle_update(command_args[1:])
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
  quantvex start      Start QuantVex.
  quantvex doctor     Diagnose Setup readiness and issues.
  quantvex update     Choose Stable or Main and check for updates.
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
