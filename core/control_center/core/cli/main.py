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

CLI_FILE = Path(__file__).resolve()
ROOT = CLI_FILE.parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.control_center.cli.theme import ansi_color, load_terminal_palette

_TERMINAL_PALETTE = load_terminal_palette()

# Keep CLI symbols and user text portable across Windows console code pages.
for _stream in (sys.stdout, sys.stderr):
    _reconfigure = getattr(_stream, "reconfigure", None)
    if callable(_reconfigure):
        _reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

class _PrimaryColorStream:
    """Apply the primary QuantVex color when the terminal supports ANSI."""

    _COLOR = ansi_color(_TERMINAL_PALETTE["primary"])
    _RESET = "\x1b[0m"

    def __init__(self, stream):
        self._stream = stream

    def write(self, value):
        if not value:
            return 0
        enabled = (
            getattr(self._stream, "isatty", lambda: False)()
            and "NO_COLOR" not in os.environ
            and os.environ.get("TERM", "") != "dumb"
        )
        if enabled:
            value = f"{self._COLOR}{value}{self._RESET}"
        return self._stream.write(value)

    def __getattr__(self, name):
        return getattr(self._stream, name)


class _SecondaryColorStream(_PrimaryColorStream):
    """Use the secondary color for setup work, spinners, and completion lines."""

    _COLOR = ansi_color(_TERMINAL_PALETTE["secondary"])


from core.control_center.platform_utils import get_platform_info
from core.control_center.validation.validators import (
    validate_environment_manifest,
    validate_environment_state,
    validate_locked_packages,
    validate_project_registration,
    validate_system_info,
)

# Keep all Python-owned CLI output in the QuantVex brand color.
if not isinstance(sys.stdout, _PrimaryColorStream):
    sys.stdout = _PrimaryColorStream(sys.stdout)
if not isinstance(sys.stderr, _PrimaryColorStream):
    sys.stderr = _PrimaryColorStream(sys.stderr)

ENV = ROOT / "essentials" / "runtime"
STATE_FILE = ENV / "state" / "environment.json"
MANIFEST_FILE = ENV / "manifests" / "bootstrap_manifest.json"
VERSION_FILE = ROOT / "core" / "control_center" / "app" / "version.json"
VALID_COMMANDS = ("help", "version", "setup", "start", "doctor", "update")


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
    runtime = get_platform_info()
    return {
        "python": ENV / "environment" / ".venv" / runtime.scripts_directory / runtime.python_executable,
        "uv": ENV / "tools" / "uv" / runtime.uv_executable,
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
    return get_platform_info().platform_key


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
        "venv": "essentials/runtime/environment/.venv",
        "lockfile": "essentials/runtime/manifests/application-requirements.lock",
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


def current_os_name() -> str:
    """Return the operating-system name used by saved system identity."""
    return {"windows": "windows", "linux": "linux", "darwin": "macos"}.get(
        platform.system().casefold(), ""
    )


def check_session_environment() -> tuple[bool, str]:
    """Run the read-only basic environment validators without changing project files."""
    try:
        registration = load_project_registration()
        manifest = load_manifest()
        version = load_version()
        system_info_path = ROOT / "data" / "registration" / "system_info.json"
        expected_os = current_os_name()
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
        expected_venv = (ENV / "environment" / ".venv").resolve()
        expected_base = (ENV / "python").resolve()
        actual_prefix = Path(sys.prefix).resolve()
        actual_base = Path(sys.base_prefix).resolve()
        running_in_application_venv = (
            actual_prefix == expected_venv
            and actual_base.is_relative_to(expected_base)
            and f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}" == manifest.get("python_version")
        )
        running_in_managed_base = False
        try:
            from core.control_center.runtime.manager import RuntimeManager

            managed_probe = RuntimeManager(ROOT).find_managed_python()
            running_in_managed_base = Path(sys.executable).resolve() == managed_probe.executable
        except (OSError, ValueError, RuntimeError):
            running_in_managed_base = False
        state_valid, _, state_reason = validate_environment_state(
            STATE_FILE,
            expected_project_id=registration["project_id"],
            project_root=ROOT,
            expected_platform=platform_key(),
            expected_product_version=version["version"],
            expected_python_version=manifest["python_version"],
            expected_uv_version=manifest["uv_version"],
            lock_path=lock,
            expected_venv="essentials/runtime/environment/.venv",
            expected_lockfile="essentials/runtime/manifests/application-requirements.lock",
        )

        valid = (
            state_valid
            and uv_available
            and locations["python"].is_file()
            and (running_in_application_venv or running_in_managed_base)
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
    """Prepare identity and the pinned runtime through Python orchestration."""
    try:
        from core.control_center.setup.orchestrator import SetupOrchestrator

        def show_setup_progress(message: str) -> None:
            if os.environ.get("QV_BASE_BOOTSTRAP_COMPLETED") == "1" and (
                message.startswith("Checking Python ") or message.startswith("Python ") and message.endswith("is ready")
            ):
                return
            # Setup progress is green; the welcome and final success remain brand teal.
            stream = getattr(sys.stdout, "_stream", sys.stdout)
            green = ansi_color(_TERMINAL_PALETTE["secondary"])
            reset = "\x1b[0m"
            if message.startswith("Checking "):
                output = message
            elif message.endswith("ready"):
                output = f"  {chr(0x2713)} {message}"
            else:
                output = f"  {message}"
            if "NO_COLOR" not in os.environ and os.environ.get("TERM", "") != "dumb":
                stream.write(f"{green}{output}{reset}\n")
            else:
                stream.write(output + "\n")
            stream.flush()
        original_stdout = sys.stdout
        sys.stdout = _SecondaryColorStream(getattr(original_stdout, "_stream", original_stdout))
        try:
            SetupOrchestrator(ROOT, progress=show_setup_progress).run()
        finally:
            sys.stdout = original_stdout
        app_python = ENV / "environment" / ".venv" / get_platform_info().scripts_directory / get_platform_info().python_executable
        if not app_python.is_file():
            raise RuntimeError("The prepared application Python interpreter is missing.")
        verification = subprocess.run(
            [str(app_python), "-B", str(CLI_FILE), "--check-session-ready"],
            cwd=ROOT,
            env=local_uv_environment(),
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
        )
        if verification.returncode != 0:
            detail = verification.stderr.strip() or verification.stdout.strip()
            raise RuntimeError(detail or "The prepared application environment failed readiness verification.")
    except Exception as exc:  # noqa: BLE001 - setup boundary logs full details and returns a controlled failure.
        write_setup_error("core/control_center/setup/orchestrator.py", exc)
        experience("Setup could not verify the prepared environment.", good=False)
        print("      Review the setup log and retry 'quantvex setup'.")
        return 2
    print()
    print("Wow! QuantVex is ready!")
    return 0


def inspect() -> tuple[list[tuple[str, bool, str]], dict | None]:
    checks: list[tuple[str, bool, str]] = []
    # Doctor builds the same readiness result from its diagnostic checks below.
    readiness_ok = True
    readiness_reason = ""
    try:
        manifest = load_manifest()
        checks.append(("Pinned environment manifest", True, str(MANIFEST_FILE)))
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        manifest = None
        readiness_reason = str(exc) or "The pinned environment configuration is missing or invalid."
        checks.append(("Pinned environment manifest", False, str(exc)))

    registration = None
    try:
        registration = load_project_registration()
        checks.append(("Project registration", True, "Project registration is valid."))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        readiness_reason = "Project environment registration is missing, invalid, or outdated."
        checks.append(("Project registration", False, "Project registration is missing, invalid, or belongs to another location."))

    system_info_path = ROOT / "data" / "registration" / "system_info.json"
    expected_os = current_os_name()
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
        if registration is None:
            raise ValueError("Project registration is unavailable.")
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
            expected_venv="essentials/runtime/environment/.venv",
            expected_lockfile="essentials/runtime/manifests/application-requirements.lock",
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
        checks.append(("Pinned uv version", uv_probe.returncode == 0 and expected_uv is not None and actual_uv.startswith(expected_uv),
                       f"Expected {expected_uv}; found {actual_uv}"))
    else:
        checks.append(("Pinned uv version", False, "Project-local uv is missing."))

    readiness_checks = {label: passed for label, passed, _ in checks}
    required_readiness_checks = (
        "Pinned environment manifest",
        "Project registration",
        "Saved system identification",
        "Project virtual environment",
        "Project-local uv",
        "Dependency lockfile",
        "Pinned package versions",
        "Installed package consistency",
        "Environment verification record",
        "Python runtime version",
        "Pinned uv version",
    )
    readiness_ok = all(readiness_checks.get(label, False) for label in required_readiness_checks)
    expected_venv = (ENV / "environment" / ".venv").resolve()
    expected_base = (ENV / "python").resolve()
    running_venv = (
        Path(sys.prefix).resolve() == expected_venv
        and Path(sys.base_prefix).resolve().is_relative_to(expected_base)
    )
    running_base = (
        Path(sys.prefix).resolve().is_relative_to(expected_base)
        and Path(sys.executable).resolve().is_relative_to(expected_base)
    )
    runtime_identity_ok = (
        (running_venv or running_base)
        and manifest is not None
        and f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}" == manifest.get("python_version")
    )
    readiness_ok = readiness_ok and runtime_identity_ok
    if not readiness_ok and not readiness_reason:
        readiness_reason = "Project environment identity or pinned configuration has changed."

    checks.append((
        "Environment and pinned package readiness",
        readiness_ok,
        readiness_reason or "Environment identity and all locked package versions are verified.",
    ))
    return checks, state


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


def _clear_update_selection(line_count: int = 4) -> None:
    """Remove the complete temporary channel menu from an interactive terminal."""
    if sys.stdout.isatty():
        # Return to column 1, move to the menu heading, then clear the menu.
        sys.stdout.write(f"\r\x1b[{line_count}A\x1b[J")
        sys.stdout.flush()


def _check_main_updates() -> int:
    """Compare this official QuantVex Git checkout with the official Main commit."""
    from core.control_center.update.main_checker import MainCheckError
    from core.control_center.update.orchestrator import check_for_main_updates

    try:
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

    def apply_main_update() -> None:
        from core.control_center.update.orchestrator import run_main_update

        update = run_main_update(result, ROOT, progress=print)
        print(f"✓ Downloaded and verified commit {update.downloaded.commit[:12]}")
        print(f"✓ Applied {update.installed.installed_files} updated files")
        print(f"✓ Verified QuantVex {update.verification.product_version}")
        print("QuantVex has been updated successfully.")

    return _select_available_update(
        f"latest Main ({result.latest_commit[:12]})",
        update_action=apply_main_update,
    )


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
    """Ask for a specific update source on every bare update invocation."""
    print("Choose an update channel:")
    print("  1. Main    - Latest commit from the public Main branch")
    print("  2. Alpha   - Latest official Alpha release")
    print("  3. Beta    - Latest official Beta release")
    print("  4. Stable  - Latest official Stable release")
    print("  Press Esc to Exit")
    print("Select channel [1/2/3/4]: ", end="", flush=True)
    menu_line_count = 6
    try:
        while True:
            choice = _read_update_selection_key()
            if choice in ("", "\r", "\n"):
                continue
            if choice in ("1", "2", "3", "4", "\x1b"):
                break
            print("\nInvalid selection. Choose 1, 2, 3, 4, or press Esc: ", end="", flush=True)
            menu_line_count += 1
    except (EOFError, KeyboardInterrupt):
        _clear_update_selection(menu_line_count)
        print("Update cancelled. Nothing was changed.")
        return None

    _clear_update_selection(menu_line_count)
    if choice == "\x1b":
        print("Update cancelled. Nothing was changed.")
        return None
    return {"1": "main", "2": "alpha", "3": "beta", "4": "stable"}[choice]


def _select_available_update(version_label: str, *, update_action=None) -> int:
    """Offer an update and run its channel-specific installation workflow when selected."""
    print("New Update Available.")
    print("Would you like to update?")
    print(f"  1) Update to {version_label}")
    print("     Press Esc to Exit")
    print("Choose option: ", end="", flush=True)

    try:
        while True:
            choice = _read_update_selection_key()
            if choice in ("", "\r", "\n"):
                continue
            if choice in ("1", "\x1b"):
                break
            print("\nInvalid selection. Choose 1 or press Esc: ", end="", flush=True)
    except (EOFError, KeyboardInterrupt):
        print("\nUpdate cancelled. Nothing was changed.")
        return 0

    print()
    if choice == "\x1b":
        print("Update cancelled. Nothing was changed.")
        return 0

    if update_action is None:
        print("Update installation is not available for this channel yet. Nothing was changed.")
        return 0

    try:
        update_action()
    except Exception as exc:  # noqa: BLE001 - contain unexpected updater failures so the CLI can log them and return a controlled error.
        write_setup_error("core/control_center/core/cli/main.py", exc)
        experience("The update could not be completed.", good=False)
        print(f"      {exc}")
        print("      Pre-update backup and automatic rollback are not available yet.")
        print("      Review the update log before retrying.")
        return 2
    return 0


def _check_release_updates(channel: str = "stable") -> int:
    """Compare the installed product version with one published release stage."""
    from core.control_center.update.release_checker import (
        ReleaseCheckError,
        check_available_releases,
    )

    stage_by_channel = {"alpha": "Alpha", "beta": "Beta", "stable": "Stable"}
    stage = stage_by_channel.get(channel)
    if stage is None:
        experience("The selected release channel is not supported.", good=False)
        return 2

    try:
        version = load_version()
        catalog = check_available_releases(version["version"])
    except ReleaseCheckError as exc:
        experience(f"Could not check for QuantVex {stage} releases: {exc}", good=False)
        return 2
    except (OSError, ValueError, KeyError, TypeError) as exc:
        experience(f"Unable to check for QuantVex {stage} releases: {exc}", good=False)
        return 2

    selected = next((item.result for item in catalog.releases if item.stage == stage), None)
    if selected is None:
        if catalog.has_published_releases:
            print(f"No newer official QuantVex {stage} release is available.")
        else:
            print("No official QuantVex release is available yet.")
        return 0
    if not selected.latest_version:
        experience(f"The {stage} release checker returned an unexpected result.", good=False)
        return 2

    return _select_available_update(f"{stage} {selected.latest_version}")


def handle_update(command_args: list[str]) -> int:
    """Select a channel interactively and run its read-only version check."""
    if command_args:
        print("Usage: quantvex update")
        print("Choose Main, Alpha, Beta, or Stable from the interactive channel menu.")
        return 2

    channel = _select_update_channel()
    if channel is None:
        return 0
    if channel == "main":
        return _check_main_updates()
    return _check_release_updates(channel)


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
        _reconfigure = getattr(sys.stdout, "reconfigure", None)
        if callable(_reconfigure):
            _reconfigure(encoding="utf-8")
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
        description="Prepare and diagnose QuantVex.",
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
  quantvex update     Choose Main, Alpha, Beta, or Stable and check for updates.
"""
        )
        return 0
    if args.command == "version":
        return show_version()
    if args.command == "setup":
        return run_setup()
    if args.command == "doctor":
        return show_doctor()
    if args.command == "start":
        return start_quantvex()

    # argparse choices make this unreachable; retain an explicit integer fallback.
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001 - final CLI boundary must log unexpected failures safely.
        write_setup_error("core/control_center/core/cli/main.py", exc)
        print("Sorry, there was an issue in core/control_center/core/cli/main.py.", file=sys.stderr)
        print("Detailed error information has been saved to the QuantVex setup log.", file=sys.stderr)
        raise SystemExit(1)
