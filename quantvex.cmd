@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem Keep Unicode CLI symbols consistent in the Windows console.
chcp 65001 >nul
rem Root Windows entry point. Shared behavior lives in the project-local launcher.
for %%I in ("%~dp0application\launcher\windows\quantvex.ps1") do set "QV_LAUNCHER=%%~fI"
if not exist "%QV_LAUNCHER%" (
    echo QuantVex launcher is missing: application\launcher\windows\quantvex.ps1
    exit /b 2
)
powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%QV_LAUNCHER%" %*
exit /b %ERRORLEVEL%
