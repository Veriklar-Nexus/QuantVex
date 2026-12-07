: <<'QV_POSIX'
@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem Single cross-platform bootstrap: CMD runs this section on Windows.
set "QV_SOURCE=%~dp0"
set "QV_LAUNCHER=%QV_SOURCE%application\control_center\quantvex.cmd"
set "QV_MANIFEST=%QV_SOURCE%data\registration\installation.json"
set "QV_MARKER=%QV_SOURCE%data\registration\.bootstrap-relocated"

if not exist "%QV_SOURCE%README.md" (
  echo Sorry, this setup bootstrap could not find a complete QuantVex project.
  exit /b 2
)
if not exist "%QV_LAUNCHER%" (
  echo Sorry, the permanent QuantVex setup command is missing.
  exit /b 2
)

if exist "%QV_MANIFEST%" goto :project_root
if exist "%QV_MARKER%" goto :project_root
goto :relocate

:project_root
set "QV_RETRY=0"
if exist "%QV_MARKER%" set "QV_RETRY=1"
call "%QV_LAUNCHER%" setup
set "QV_SETUP_RESULT=%ERRORLEVEL%"
if not "%QV_SETUP_RESULT%"=="0" exit /b %QV_SETUP_RESULT%
if "%QV_RETRY%"=="1" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$root=[IO.Path]::GetFullPath($env:QV_SOURCE).TrimEnd('\'); $marker=Join-Path $root 'data\registration\.bootstrap-relocated'; $original=[IO.Path]::GetFullPath([IO.File]::ReadAllText($marker).Trim()); if ($original.StartsWith($root + '\',[StringComparison]::OrdinalIgnoreCase) -and (Test-Path -LiteralPath $original -PathType Container)) { $items=@(Get-ChildItem -LiteralPath $original -Force); if ($items.Count -eq 1 -and $items[0].Name -eq 'setup.cmd' -and -not $items[0].PSIsContainer) { Remove-Item -LiteralPath $items[0].FullName -Force; Remove-Item -LiteralPath $original -Force } }; Remove-Item -LiteralPath $marker -Force"
  if errorlevel 1 (
    echo QuantVex is ready, but temporary bootstrap cleanup could not finish.
    exit /b 0
  )
  start "" /b cmd.exe /d /c "ping -n 2 127.0.0.1 >nul & del /F /Q ""%QV_SOURCE%setup.cmd"" >nul 2>&1"
)
exit /b 0

:relocate
for %%I in ("%~dp0..") do set "QV_TARGET=%%~fI"
if /I "%QV_SOURCE:~0,-1%"=="%QV_TARGET%" (
  echo Sorry, the installation folder could not be determined.
  exit /b 2
)

echo.
echo QuantVex will place the project contents in:
echo "%QV_TARGET%"
echo.
echo Existing destination files will not be overwritten.
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$src=$env:QV_SOURCE.TrimEnd('\'); $dst=$env:QV_TARGET; $items=@(Get-ChildItem -LiteralPath $src -Force); $conflicts=@($items | Where-Object { Test-Path -LiteralPath (Join-Path $dst $_.Name) }); if ($conflicts.Count) { Write-Host 'ERROR: Destination already contains conflicting items:' -ForegroundColor Red; $conflicts | ForEach-Object { Write-Host ('  ' + $_.Name) }; exit 3 }"
if errorlevel 1 exit /b 3
choice /C YN /N /M "Continue with relocation and setup? [Y/N] "
if errorlevel 2 exit /b 1

rem Move project items, install the retry bootstrap, and write recovery state as one transaction.
set "QV_MARKER=%QV_TARGET%\data\registration\.bootstrap-relocated"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$src=$env:QV_SOURCE.TrimEnd('\'); $dst=$env:QV_TARGET; $items=@(Get-ChildItem -LiteralPath $src -Force | Where-Object { $_.Name -ne 'setup.cmd' }); $moved=New-Object 'System.Collections.Generic.List[string]'; $bootstrap=Join-Path $dst 'setup.cmd'; $marker=$env:QV_MARKER; try { foreach ($item in $items) { Move-Item -LiteralPath $item.FullName -Destination $dst -ErrorAction Stop; $moved.Add($item.Name) }; if (-not (Test-Path -LiteralPath (Join-Path $dst 'application\control_center\quantvex.cmd'))) { throw 'Permanent setup command is missing after relocation.' }; Copy-Item -LiteralPath (Join-Path $src 'setup.cmd') -Destination $bootstrap -ErrorAction Stop; $dir=Split-Path -Parent $marker; New-Item -ItemType Directory -Path $dir -Force | Out-Null; [IO.File]::WriteAllText($marker, $env:QV_SOURCE, [Text.Encoding]::UTF8) } catch { Remove-Item -LiteralPath $bootstrap -Force -ErrorAction SilentlyContinue; Remove-Item -LiteralPath $marker -Force -ErrorAction SilentlyContinue; for ($i=$moved.Count-1; $i -ge 0; $i--) { Move-Item -LiteralPath (Join-Path $dst $moved[$i]) -Destination $src -ErrorAction SilentlyContinue }; Write-Host 'Relocation failed. The source files have been restored where possible.' -ForegroundColor Red; exit 4 }"
if errorlevel 1 exit /b 4
set "QV_LAUNCHER=%QV_TARGET%\application\control_center\quantvex.cmd"
if not exist "%QV_LAUNCHER%" exit /b 4
call "%QV_LAUNCHER%" setup
set "QV_SETUP_RESULT=%ERRORLEVEL%"
if not "%QV_SETUP_RESULT%"=="0" (
  echo.
  echo Setup could not be completed. Retry with "%QV_TARGET%\setup.cmd".
  echo The source folder and recovery information have been retained.
  exit /b %QV_SETUP_RESULT%
)

del /F /Q "%QV_MARKER%" >nul 2>&1
del /F /Q "%QV_TARGET%\setup.cmd" >nul 2>&1
start "" /b cmd.exe /d /c "ping -n 2 127.0.0.1 >nul & rmdir /S /Q ""%QV_SOURCE%"" >nul 2>&1"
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
MARKER="$PROJECT_ROOT/data/registration/.bootstrap-relocated"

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

cleanup_relocated_source() {
    original_source=$1
    case "$original_source" in
        "$PROJECT_ROOT"/*)
            if [ -d "$original_source" ] && [ -f "$original_source/setup.cmd" ]; then
                for leftover in "$original_source"/* "$original_source"/.[!.]* "$original_source"/..?*; do
                    [ -e "$leftover" ] || [ -L "$leftover" ] || continue
                    [ "${leftover##*/}" = setup.cmd ] && continue
                    return
                done
                rm -f "$original_source/setup.cmd"
                rmdir "$original_source" 2>/dev/null || true
            fi
            ;;
    esac
}

if [ -f "$MANIFEST" ] || [ -f "$MARKER" ]; then
    RETRY=0
    [ -f "$MARKER" ] && RETRY=1
    "$PYTHON" "$CLI" setup
    RESULT=$?
    if [ "$RESULT" -eq 0 ] && [ "$RETRY" -eq 1 ]; then
        ORIGINAL_SOURCE=$(cat "$MARKER")
        cleanup_relocated_source "$ORIGINAL_SOURCE"
        rm -f "$MARKER" "$PROJECT_ROOT/setup.cmd"
    fi
    exit "$RESULT"
fi

TARGET=$(dirname "$PROJECT_ROOT")
printf '\nQuantVex will place the project contents in:\n%s\n\n' "$TARGET"
printf 'Existing destination files will not be overwritten.\nContinue with relocation and setup? [Y/N] '
IFS= read -r answer || exit 1
case "$answer" in Y|y|YES|yes) ;; *) exit 1 ;; esac

for item in "$PROJECT_ROOT"/* "$PROJECT_ROOT"/.[!.]* "$PROJECT_ROOT"/..?*; do
    [ -e "$item" ] || [ -L "$item" ] || continue
    name=${item##*/}
    if [ -e "$TARGET/$name" ] || [ -L "$TARGET/$name" ]; then
        printf 'ERROR: Destination already contains: %s\n' "$name" >&2
        exit 3
    fi
done

MOVED_NAMES=''
for item in "$PROJECT_ROOT"/* "$PROJECT_ROOT"/.[!.]* "$PROJECT_ROOT"/..?*; do
    [ -e "$item" ] || [ -L "$item" ] || continue
    name=${item##*/}
    [ "$name" = setup.cmd ] && continue
    if ! mv "$item" "$TARGET/$name"; then
        printf '%s\n' "$MOVED_NAMES" | while IFS= read -r moved_name; do
            [ -n "$moved_name" ] && mv "$TARGET/$moved_name" "$PROJECT_ROOT/$moved_name" 2>/dev/null || true
        done
        echo "Relocation failed. Previously moved project items were restored where possible." >&2
        exit 4
    fi
    MOVED_NAMES="${MOVED_NAMES}${name}
"
done

if ! cp -p "$PROJECT_ROOT/setup.cmd" "$TARGET/setup.cmd"; then
    printf '%s\n' "$MOVED_NAMES" | while IFS= read -r moved_name; do
        [ -n "$moved_name" ] && mv "$TARGET/$moved_name" "$PROJECT_ROOT/$moved_name" 2>/dev/null || true
    done
    echo "The bootstrap could not be copied to the destination; source files were restored where possible." >&2
    exit 4
fi

TARGET_MARKER="$TARGET/data/registration/.bootstrap-relocated"
if ! mkdir -p "$(dirname "$TARGET_MARKER")" || ! printf '%s\n' "$PROJECT_ROOT" > "$TARGET_MARKER"; then
    rm -f "$TARGET/setup.cmd"
    printf '%s\n' "$MOVED_NAMES" | while IFS= read -r moved_name; do
        [ -n "$moved_name" ] && mv "$TARGET/$moved_name" "$PROJECT_ROOT/$moved_name" 2>/dev/null || true
    done
    echo "Recovery information could not be saved; source files were restored where possible." >&2
    exit 4
fi

case "$PYTHON" in
    "$PROJECT_ROOT"/*) PYTHON="$TARGET/${PYTHON#"$PROJECT_ROOT"/}" ;;
esac
TARGET_CLI="$TARGET/application/control_center/cli.py"
"$PYTHON" "$TARGET_CLI" setup
RESULT=$?
if [ "$RESULT" -ne 0 ]; then
    echo "Setup could not be completed. Retry with: sh '$TARGET/setup.cmd'" >&2
    echo "The source folder and recovery information have been retained." >&2
    exit "$RESULT"
fi

rm -f "$TARGET_MARKER" "$TARGET/setup.cmd" "$PROJECT_ROOT/setup.cmd"
rmdir "$PROJECT_ROOT" 2>/dev/null || true
printf '\nQuantVex setup completed successfully.\n'
exit 0
