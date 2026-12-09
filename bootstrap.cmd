@echo off
rem ============================================================
rem QuantVex Universal Bootstrap - Windows Wrapper
rem ============================================================
setlocal EnableExtensions DisableDelayedExpansion

rem Resolve the project root from the current directory.
set "QV_START_DIR=%CD%"
call :find_root "%QV_START_DIR%"
if not defined QV_ROOT (
    echo Error: Not inside a QuantVex project. Run from its root or a subdirectory.
    exit /b 1
)
set "QUANTVEX_PROJECT_ROOT=%QV_ROOT%"
set "QUANTVEX_BOOTSTRAP_MODE=1"

rem Detect native architecture, including 32-bit processes on 64-bit Windows.
set "QV_ARCH=%PROCESSOR_ARCHITECTURE%"
if defined PROCESSOR_ARCHITEW6432 set "QV_ARCH=%PROCESSOR_ARCHITEW6432%"
if /I "%QV_ARCH%"=="AMD64" set "QV_ARCH=x86_64"
if /I "%QV_ARCH%"=="X86" set "QV_ARCH=x86"
if /I "%QV_ARCH%"=="ARM64" set "QV_ARCH=arm64"
if not "%QV_ARCH%"=="x86_64" (
    echo Error: No verified pinned Windows bootstrap runtime is available for %QV_ARCH%.
    echo        Setup stopped without downloading an unverified runtime.
    exit /b 1
)
set "PLATFORM_KEY=windows-%QV_ARCH%"

rem The runtime manifest is the single source of truth for the pinned version and archive hash.
set "QV_RUNTIME_MANIFEST=%QUANTVEX_PROJECT_ROOT%\application\environment\manifests\runtime_manifest.json"
if not exist "%QV_RUNTIME_MANIFEST%" (
    echo Error: Pinned runtime manifest is missing: %QV_RUNTIME_MANIFEST%
    exit /b 1
)
for /f "tokens=1,* delims==" %%A in ('powershell -NoProfile -NonInteractive -Command "$m=Get-Content -LiteralPath '%QV_RUNTIME_MANIFEST%' -Raw | ConvertFrom-Json; $p=$m.platforms.'windows-x86_64'; if (-not $p) { exit 2 }; Write-Output ('QV_RUNTIME_VERSION='+$m.version); Write-Output ('QV_RUNTIME_URL='+$p.url); Write-Output ('QV_RUNTIME_SHA256='+$p.sha256)"') do set "%%A=%%B"
if not defined QV_RUNTIME_VERSION (
    echo Error: Could not read the pinned Python version from runtime_manifest.json.
    exit /b 1
)
if not defined QV_RUNTIME_URL (
    echo Error: Could not read the pinned Python download URL from runtime_manifest.json.
    exit /b 1
)
if not defined QV_RUNTIME_SHA256 (
    echo Error: Could not read the pinned Python SHA256 from runtime_manifest.json.
    exit /b 1
)
powershell -NoProfile -NonInteractive -Command "if ('%QV_RUNTIME_SHA256%' -notmatch '^[A-Fa-f0-9]{64}$') { exit 1 }"
if errorlevel 1 (
    echo Error: The pinned Python SHA256 in runtime_manifest.json is missing or invalid.
    exit /b 1
)
set "BOOTSTRAP_PYTHON_VERSION=%QV_RUNTIME_VERSION%"
set "BOOTSTRAP_PYTHON_DIR=%QUANTVEX_PROJECT_ROOT%\application\environment\python\.bootstrap-%PLATFORM_KEY%"
set "BOOTSTRAP_PYTHON_EXE=%BOOTSTRAP_PYTHON_DIR%\python.exe"
set "BOOTSTRAP_PYTHON_URL=%QV_RUNTIME_URL%"
set "BOOTSTRAP_PYTHON_SHA256=%QV_RUNTIME_SHA256%"
set "QV_TEMP_DIR=%QUANTVEX_PROJECT_ROOT%\application\environment\temp"
set "TMP_ARCHIVE=%QV_TEMP_DIR%\qv-bootstrap-python-%BOOTSTRAP_PYTHON_VERSION%-%RANDOM%.zip"

rem Reject junctions/symlinks in every existing path used before Python starts.
powershell -NoProfile -NonInteractive -Command "$paths=@('%QUANTVEX_PROJECT_ROOT%','%QUANTVEX_PROJECT_ROOT%application','%QUANTVEX_PROJECT_ROOT%application\environment','%QUANTVEX_PROJECT_ROOT%application\environment\python','%BOOTSTRAP_PYTHON_DIR%','%BOOTSTRAP_PYTHON_EXE%','%QV_TEMP_DIR%','%QV_RUNTIME_MANIFEST%','%QUANTVEX_PROJECT_ROOT%bootstrap.py'); foreach($p in $paths){ if(Test-Path -LiteralPath $p){ $i=Get-Item -LiteralPath $p -Force; if(($i.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0){ Write-Error ('Refusing reparse point: '+$p); exit 1 } } }"
if errorlevel 1 (
    echo Error: A bootstrap path is a symbolic link or junction. Setup stopped.
    exit /b 1
)

rem Reuse an existing bootstrap only when its exact version executes.
if exist "%BOOTSTRAP_PYTHON_EXE%" (
    echo Validating existing bootstrap Python...
    "%BOOTSTRAP_PYTHON_EXE%" -c "import sys; raise SystemExit(0 if sys.version.split()[0] == '%BOOTSTRAP_PYTHON_VERSION%' else 1)" >nul 2>nul
    if not errorlevel 1 goto :run_bootstrap
    echo Existing bootstrap Python is invalid or has the wrong version; refreshing it.
)
goto :download_bootstrap

:download_bootstrap
echo Downloading pinned bootstrap Python %BOOTSTRAP_PYTHON_VERSION%...
if not exist "%QV_TEMP_DIR%" mkdir "%QV_TEMP_DIR%"
if errorlevel 1 (
    echo Error: Could not create project-local temporary directory.
    exit /b 1
)
if not exist "%BOOTSTRAP_PYTHON_DIR%" mkdir "%BOOTSTRAP_PYTHON_DIR%"
if errorlevel 1 (
    echo Error: Could not create project-local bootstrap directory.
    exit /b 1
)
powershell -NoProfile -NonInteractive -Command "try { Invoke-WebRequest -Uri '%BOOTSTRAP_PYTHON_URL%' -OutFile '%TMP_ARCHIVE%' -UseBasicParsing -ErrorAction Stop } catch { Write-Error $_; exit 1 }"
if errorlevel 1 (
    echo Error: Failed to download bootstrap Python.
    if exist "%TMP_ARCHIVE%" del "%TMP_ARCHIVE%" >nul 2>nul
    exit /b 1
)
set "QV_ACTUAL_HASH="
for /f "usebackq delims=" %%H in (`powershell -NoProfile -NonInteractive -Command "(Get-FileHash -LiteralPath '%TMP_ARCHIVE%' -Algorithm SHA256 -ErrorAction Stop).Hash"`) do set "QV_ACTUAL_HASH=%%H"
if not defined QV_ACTUAL_HASH (
    echo Error: Could not calculate bootstrap archive SHA256.
    if exist "%TMP_ARCHIVE%" del "%TMP_ARCHIVE%" >nul 2>nul
    exit /b 1
)
if /I not "%QV_ACTUAL_HASH%"=="%BOOTSTRAP_PYTHON_SHA256%" (
    echo Error: Bootstrap Python SHA256 verification failed.
    echo Expected: %BOOTSTRAP_PYTHON_SHA256%
    echo Actual:   %QV_ACTUAL_HASH%
    if exist "%TMP_ARCHIVE%" del "%TMP_ARCHIVE%" >nul 2>nul
    exit /b 1
)
powershell -NoProfile -NonInteractive -Command "try { Expand-Archive -LiteralPath '%TMP_ARCHIVE%' -DestinationPath '%BOOTSTRAP_PYTHON_DIR%' -Force -ErrorAction Stop } catch { Write-Error $_; exit 1 }"
if errorlevel 1 (
    echo Error: Failed to extract bootstrap Python.
    if exist "%TMP_ARCHIVE%" del "%TMP_ARCHIVE%" >nul 2>nul
    exit /b 1
)
if exist "%TMP_ARCHIVE%" del "%TMP_ARCHIVE%" >nul 2>nul
if not exist "%BOOTSTRAP_PYTHON_EXE%" (
    echo Error: Bootstrap Python executable is missing after extraction.
    exit /b 1
)
"%BOOTSTRAP_PYTHON_EXE%" -c "import sys; raise SystemExit(0 if sys.version.split()[0] == '%BOOTSTRAP_PYTHON_VERSION%' else 1)" >nul 2>nul
if errorlevel 1 (
    echo Error: Downloaded bootstrap Python does not match pinned version %BOOTSTRAP_PYTHON_VERSION%.
    exit /b 1
)
echo Bootstrap Python %BOOTSTRAP_PYTHON_VERSION% verified.

goto :run_bootstrap

:run_bootstrap
"%BOOTSTRAP_PYTHON_EXE%" -B -s -I "%QUANTVEX_PROJECT_ROOT%\bootstrap.py" %*
exit /b %ERRORLEVEL%

:find_root
set "QV_CHECK=%~f1"
:find_loop
if exist "%QV_CHECK%\README.md" if exist "%QV_CHECK%\application\control_center\cli.py" (
    set "QV_ROOT=%QV_CHECK%\"
    goto :eof
)
for %%I in ("%QV_CHECK%\..") do set "QV_PARENT=%%~fI"
if "%QV_PARENT%"=="%QV_CHECK%" (
    set "QV_ROOT="
    goto :eof
)
set "QV_CHECK=%QV_PARENT%"
goto :find_loop
