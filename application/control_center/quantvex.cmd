@echo off
setlocal
set "PYTHONDONTWRITEBYTECODE=1"
for %%I in ("%~dp0..\..") do set "QV_ROOT=%%~fI"

if exist "%QV_ROOT%\application\environment\python\cpython-3.14.10-windows-x86_64-none\python.exe" (
    set "QV_APP_DIR=application"
) else if exist "%QV_ROOT%\Application\environment\python\cpython-3.14.10-windows-x86_64-none\python.exe" (
    set "QV_APP_DIR=Application"
) else (
    echo Sorry, QuantVex could not find a required runtime. Please check your installation and try again.
    exit /b 2
)

set "QV_PYTHON=%QV_ROOT%\%QV_APP_DIR%\environment\python\cpython-3.14.10-windows-x86_64-none\python.exe"
set "QV_CLI=%~dp0cli.py"

if not exist "%QV_CLI%" (
    echo Sorry, QuantVex could not start because a required component is missing. Please check your installation and try again.
    exit /b 2
)

"%QV_PYTHON%" "%QV_CLI%" %*
exit /b %ERRORLEVEL%