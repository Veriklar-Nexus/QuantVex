@echo off
setlocal EnableExtensions

rem QuantVex Windows setup entry point.
rem From the project root, prepare the environments directly.
rem From a downloaded nested source folder, preserve the existing relocation flow.

set "QV_SOURCE=%~dp0"
set "QV_ROBO_SOURCE=%~dp0."
for %%I in ("%~dp0..") do set "QV_TARGET=%%~fI"
set "QV_LAUNCHER=%QV_SOURCE%application\control_center\quantvex.cmd"

if exist "%QV_SOURCE%README.md" if exist "%QV_LAUNCHER%" goto :project_root
goto :relocate

:project_root
call "%QV_LAUNCHER%" setup
set "QV_SETUP_RESULT=%ERRORLEVEL%"
if not "%QV_SETUP_RESULT%"=="0" exit /b %QV_SETUP_RESULT%

rem Keep launchers only in the explicitly marked local developer workspace.
if exist "%QV_SOURCE%.git\quantvex-development" exit /b 0
for %%F in (setup setup.cmd setup.ps1) do (
  if exist "%QV_SOURCE%%%F" del /F /Q "%QV_SOURCE%%%F" >nul 2>&1
)
exit /b 0

:relocate
set "QV_LAUNCHER=%QV_TARGET%\application\control_center\quantvex.cmd"

if not exist "%QV_SOURCE%README.md" (
  echo Sorry, this setup launcher could not find a complete QuantVex installation.
  exit /b 2
)
if not exist "%QV_SOURCE%application\control_center\quantvex.cmd" (
  echo Sorry, the QuantVex installation files appear to be incomplete.
  exit /b 2
)
if /I "%QV_SOURCE:~0,-1%"=="%QV_TARGET%" (
  echo Sorry, the installation folder could not be determined.
  exit /b 2
)

echo.
echo QuantVex will move the downloaded project contents to the selected installation folder.
echo.
echo Existing files in the destination will not be overwritten.
choice /C YN /N /M "Continue with relocation and setup? [Y/N] "
if errorlevel 2 exit /b 1

rem Refuse any top-level name collision before moving anything.
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$src=$env:QV_SOURCE; $dst=$env:QV_TARGET; $conflicts=@(Get-ChildItem -LiteralPath $src -Force | Where-Object { $_.Name -ne 'setup.cmd' -and (Test-Path -LiteralPath (Join-Path $dst $_.Name)) }); if ($conflicts.Count) { Write-Host 'ERROR: Destination already contains conflicting project items:' -ForegroundColor Red; $conflicts | ForEach-Object { Write-Host ('  ' + $_.Name) }; exit 3 }"
if errorlevel 1 (
  echo Relocation cancelled. Resolve the destination conflicts and retry.
  exit /b 3
)

rem Leave the source directory before moving its contents; Windows locks the current directory.
cd /d "%QV_TARGET%" || exit /b 5

rem Move all project content, including hidden .git metadata when present.
robocopy "%QV_ROBO_SOURCE%" "%QV_TARGET%" /E /MOVE /R:2 /W:1 /NFL /NDL /NJH /NJS /NP /XF setup.cmd
set "QV_ROBOCOPY=%ERRORLEVEL%"
if %QV_ROBOCOPY% GEQ 8 (
  echo Sorry, QuantVex could not move the project files. Please check the destination and try again.
  echo The shortcut has been kept for recovery. Inspect both folders before retrying.
  exit /b %QV_ROBOCOPY%
)

if not exist "%QV_LAUNCHER%" (
  echo Sorry, QuantVex could not complete the installation. Please try again.
  echo The shortcut has been kept for recovery.
  exit /b 4
)

call "%QV_LAUNCHER%" setup
set "QV_SETUP_RESULT=%ERRORLEVEL%"
if not "%QV_SETUP_RESULT%"=="0" (
  echo.
  echo Sorry, QuantVex setup could not be completed. Please try again.
  echo The setup shortcut has been kept for recovery.
  exit /b %QV_SETUP_RESULT%
)

rem Remove the bootstrap only after the relocated setup succeeds.
del /F /Q "%QV_SOURCE%setup.cmd" >nul 2>&1
if exist "%QV_SOURCE%" rmdir "%QV_SOURCE%" >nul 2>&1

echo.
echo QuantVex first-run setup completed successfully.
exit /b 0
