@echo off
rem ============================================================
rem QuantVex Universal Bootstrap - Windows Wrapper
rem Downloads bootstrap Python and runs bootstrap.py
rem ============================================================

setlocal EnableExtensions DisableDelayedExpansion

rem Find project root
set "QV_START_DIR=%CD%"
call :find_root "%QV_START_DIR%"
if not defined QV_ROOT (
    echo Error: Not inside a QuantVex project. Run from project root or subdirectory.
    exit /b 1
)

set "QUANTVEX_PROJECT_ROOT=%QV_ROOT%"
set "QUANTVEX_BOOTSTRAP_MODE=1"

rem Detect architecture
set "QV_ARCH="
for /f "tokens=2 delims==" %%A in ('wmic os get osarchitecture /value 2^>nul') do set "QV_ARCH=%%A"
if "%QV_ARCH%"=="64-bit" set "QV_ARCH=x86_64"
if "%QV_ARCH%"=="32-bit" set "QV_ARCH=x86"
if "%QV_ARCH%"=="ARM64" set "QV_ARCH=arm64"
if not defined QV_ARCH set "QV_ARCH=x86_64"

set "PLATFORM_KEY=windows-%QV_ARCH%"

rem Bootstrap Python configuration
set "BOOTSTRAP_PYTHON_VERSION=3.14.10"
set "BOOTSTRAP_PYTHON_DIR=%QUANTVEX_PROJECT_ROOT%\application\environment\python\.bootstrap-%PLATFORM_KEY%"
set "BOOTSTRAP_PYTHON_EXE=%BOOTSTRAP_PYTHON_DIR%\python.exe"
set "BOOTSTRAP_PYTHON_URL=https://www.python.org/ftp/python/%BOOTSTRAP_PYTHON_VERSION%/python-%BOOTSTRAP_PYTHON_VERSION%-embed-amd64.zip"
set "BOOTSTRAP_PYTHON_SHA256=90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159"

rem Download and verify bootstrap Python if needed
set "TMP_ARCHIVE=%QUANTVEX_PROJECT_ROOT%\application\environment\temp\qv-bootstrap-python-%RANDOM%.zip"
if not exist "%BOOTSTRAP_PYTHON_EXE%" (
    echo Downloading bootstrap Python for %PLATFORM_KEY%...
    if not exist "%BOOTSTRAP_PYTHON_DIR%" mkdir "%BOOTSTRAP_PYTHON_DIR%"
    if not exist "%QUANTVEX_PROJECT_ROOT%\application\environment\temp" mkdir "%QUANTVEX_PROJECT_ROOT%\application\environment\temp"

    rem Use PowerShell to download
    powershell -NoProfile -Command ^
        "try { Invoke-WebRequest -Uri '%BOOTSTRAP_PYTHON_URL%' -OutFile '%TMP_ARCHIVE%' -UseBasicParsing } catch { exit 1 }"
    if errorlevel 1 (
        echo Error: Failed to download bootstrap Python.
        if exist "%TMP_ARCHIVE%" del "%TMP_ARCHIVE%"
        exit /b 1
    )

    rem Verify SHA256 using PowerShell
    set "QV_HASH_VALID="
    for /f "delims=" %%H in ('powershell -NoProfile -Command "Get-FileHash -Algorithm SHA256 '%TMP_ARCHIVE%' | Select-Object -ExpandProperty Hash"') do (
        if /I "%%H"=="%BOOTSTRAP_PYTHON_SHA256%" set "QV_HASH_VALID=1"
    )

    if not defined QV_HASH_VALID (
        echo Error: SHA256 verification failed for bootstrap Python.
        echo Expected: %BOOTSTRAP_PYTHON_SHA256%
        if exist "%TMP_ARCHIVE%" del "%TMP_ARCHIVE%"
        exit /b 1
    )
    rem Extract using PowerShell
    powershell -NoProfile -Command ^
        "Expand-Archive -Path '%TMP_ARCHIVE%' -DestinationPath '%BOOTSTRAP_PYTHON_DIR%' -Force"
    if errorlevel 1 (
        echo Error: Failed to extract bootstrap Python.
        if exist "%TMP_ARCHIVE%" del "%TMP_ARCHIVE%"
        exit /b 1
    )

    if exist "%TMP_ARCHIVE%" del "%TMP_ARCHIVE%"

    if not exist "%BOOTSTRAP_PYTHON_EXE%" (
        echo Error: Bootstrap Python extraction failed.
        exit /b 1
    )

    echo Bootstrap Python ready.
)

rem Run the Python bootstrap logic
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