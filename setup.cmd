: <<'QV_POSIX'
@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem Run setup from this project root. Never move project contents or touch parent folders.
set "QV_ROOT=%~dp0"
set "QV_LAUNCHER=%QV_ROOT%application\control_center\quantvex.cmd"
set "QV_MANIFEST=%QV_ROOT%data\registration\installation.json"

if not exist "%QV_ROOT%README.md" (
  echo Sorry, this setup bootstrap could not find a complete QuantVex project.
  exit /b 2
)
if not exist "%QV_LAUNCHER%" (
  echo Sorry, the permanent QuantVex setup command is missing.
  exit /b 2
)

set "QV_FIRST_RUN=0"
if not exist "%QV_MANIFEST%" set "QV_FIRST_RUN=1"
call "%QV_LAUNCHER%" setup
set "QV_SETUP_RESULT=%ERRORLEVEL%"
if not "%QV_SETUP_RESULT%"=="0" exit /b %QV_SETUP_RESULT%

if "%QV_FIRST_RUN%"=="1" (
  rem Remove only this temporary bootstrap after successful first setup.
  set "QV_BOOTSTRAP=%~f0"
  start "" /b powershell.exe -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Remove-Item -LiteralPath $env:QV_BOOTSTRAP -Force"
)
echo.
echo QuantVex setup completed successfully.
exit /b 0
QV_POSIX

# POSIX shells execute this section with: sh ./setup.cmd
set -u
export PYTHONDONTWRITEBYTECODE=1

PROJECT_ROOT=$(CDPATH= cd "$(dirname "$0")" && pwd)
CLI="$PROJECT_ROOT/application/control_center/cli.py"
MANIFEST="$PROJECT_ROOT/data/registration/installation.json"

if [ ! -f "$PROJECT_ROOT/README.md" ] || [ ! -f "$CLI" ]; then
    echo "Sorry, this setup bootstrap could not find a complete QuantVex project." >&2
    exit 2
fi

find_python() {
    candidate=""
    if command -v python3 >/dev/null 2>&1; then
        candidate=$(command -v python3)
    elif command -v python >/dev/null 2>&1; then
        candidate=$(command -v python)
    fi
    if [ -n "$candidate" ] && "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 13) else 1)' >/dev/null 2>&1; then
        printf '%s\n' "$candidate"
        return 0
    fi

    case "$(uname -s 2>/dev/null || printf unknown)" in
        Linux*)
            for candidate in "$PROJECT_ROOT"/application/environment/python/cpython-*-linux-*/bin/python3; do
                if [ -x "$candidate" ]; then printf '%s\n' "$candidate"; return 0; fi
            done
            ;;
        Darwin*)
            for candidate in "$PROJECT_ROOT"/application/environment/python/cpython-*-darwin-*/bin/python3; do
                if [ -x "$candidate" ]; then printf '%s\n' "$candidate"; return 0; fi
            done
            ;;
    esac
    return 1
}

PYTHON=$(find_python) || {
    echo "QuantVex requires Python 3.13 or newer. Install a compatible Python runtime and retry." >&2
    exit 2
}

FIRST_RUN=0
[ -f "$MANIFEST" ] || FIRST_RUN=1
"$PYTHON" "$CLI" setup
RESULT=$?
if [ "$RESULT" -ne 0 ]; then
    exit "$RESULT"
fi

if [ "$FIRST_RUN" -eq 1 ]; then
    rm -f -- "$0"
fi
printf '\nQuantVex setup completed successfully.\n'
exit 0
