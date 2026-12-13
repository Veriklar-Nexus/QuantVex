@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem Resolve the project containing the terminal's current directory.
set "QV_SEARCH=%CD%"
:QV_FIND_PROJECT
if exist "%QV_SEARCH%\quantvex.cmd" if exist "%QV_SEARCH%\core\launcher\windows\quantvex.ps1" (
    for %%I in ("%QV_SEARCH%\quantvex.cmd") do set "QV_TARGET=%%~fI"
    goto QV_DISPATCH
)
for %%I in ("%QV_SEARCH%\..") do set "QV_PARENT=%%~fI"
if /I "%QV_PARENT%"=="%QV_SEARCH%" goto QV_NO_PROJECT
set "QV_SEARCH=%QV_PARENT%"
goto QV_FIND_PROJECT
:QV_DISPATCH
if /I not "%QV_TARGET%"=="%~f0" (
    call "%QV_TARGET%" %*
    exit /b %ERRORLEVEL%
)
rem The current project is this installation. Continue with its own launcher.
goto QV_RUN_LOCAL
:QV_NO_PROJECT
echo QuantVex could not identify a project from the current directory.
echo Open a terminal inside the QuantVex project you want to use, then retry.
exit /b 2
:QV_RUN_LOCAL
chcp 65001 >nul
for %%I in ("%~dp0core\launcher\windows\quantvex.ps1") do set "QV_LAUNCHER=%%~fI"
if not exist "%QV_LAUNCHER%" (
    echo QuantVex launcher is missing: core\launcher\windows\quantvex.ps1
    exit /b 2
)
powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%QV_LAUNCHER%" %*
exit /b %ERRORLEVEL%