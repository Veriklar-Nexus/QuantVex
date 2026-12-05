@echo off
setlocal
for %%I in ("%~dp0..\..") do set "QV_ROOT=%%~fI"

if exist "%QV_ROOT%\application\environment\python\cpython-3.14.10-windows-x86_64-none\python.exe" (
    set "QV_APP_DIR=application"
) else if exist "%QV_ROOT%\Application\environment\python\cpython-3.14.10-windows-x86_64-none\python.exe" (
    set "QV_APP_DIR=Application"
) else (
    echo ERROR: Bundled QuantVex Python runtime was not found.
    exit /b 2
)

set "QV_PYTHON=%QV_ROOT%\%QV_APP_DIR%\environment\python\cpython-3.14.10-windows-x86_64-none\python.exe"
set "QV_CLI=%~dp0cli.py"

if not exist "%QV_CLI%" (
    echo ERROR: QuantVex CLI module was not found: "%QV_CLI%"
    exit /b 2
)

"%QV_PYTHON%" "%QV_CLI%" %*
exit /b %ERRORLEVEL%