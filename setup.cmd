@echo off
setlocal EnableExtensions

rem QuantVex Windows setup entry point.
rem Fresh downloads and clones are relocated to the selected parent directory.
rem Existing installations run Setup in place.

set "QV_SOURCE=%~dp0"
set "QV_ROBO_SOURCE=%~dp0."
for %%I in ("%~dp0..") do set "QV_TARGET=%%~fI"
set "QV_LAUNCHER=%QV_SOURCE%application\control_center\quantvex.cmd"

if not exist "%QV_SOURCE%README.md" (
  echo Sorry, this setup launcher could not find a complete QuantVex project.
  exit /b 2
)
if not exist "%QV_LAUNCHER%" (
  echo Sorry, the QuantVex project files appear to be incomplete.
  exit /b 2
)

rem The installation manifest is generated locally and is not part of GitHub source.
if exist "%QV_SOURCE%data\registration\installation.json" goto :project_root
goto :relocate

:project_root
call "%QV_LAUNCHER%" setup
exit /b %ERRORLEVEL%

:relocate
if /I "%QV_SOURCE:~0,-1%"=="%QV_TARGET%" (
  echo Sorry, the installation folder could not be determined.
  exit /b 2
)

echo.
echo QuantVex will move the downloaded or cloned project contents to:
echo %QV_TARGET%
echo.
echo Existing files in the destination will not be overwritten.
choice /C YN /N /M "Continue with relocation and setup? [Y/N] "
if errorlevel 2 exit /b 1

rem Refuse every top-level name collision before moving anything.
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$src=$env:QV_SOURCE; $dst=$env:QV_TARGET; $names=@(Get-ChildItem -LiteralPath $src -Force | ForEach-Object { $_.Name }); $conflicts=@($names | Where-Object { Test-Path -LiteralPath (Join-Path $dst $_) }); if ($conflicts.Count) { Write-Host 'ERROR: Destination already contains conflicting items:' -ForegroundColor Red; $conflicts | ForEach-Object { Write-Host ('  ' + $_) }; exit 3 }"
if errorlevel 1 (
  echo Relocation cancelled. Resolve the destination conflicts and retry.
  exit /b 3
)

rem Leave the source directory before moving its contents.
cd /d "%QV_TARGET%" || exit /b 5

rem Move all project content, including hidden .git metadata when present.
rem Keep the active CMD launcher in the source until the process has finished.
robocopy "%QV_ROBO_SOURCE%" "%QV_TARGET%" /E /MOVE /R:2 /W:1 /NFL /NDL /NJH /NJS /NP /XF setup.cmd
set "QV_ROBOCOPY=%ERRORLEVEL%"
if %QV_ROBOCOPY% GEQ 8 (
  echo Sorry, QuantVex could not move the project files.
  echo The source folder and setup launcher have been kept for recovery.
  exit /b %QV_ROBOCOPY%
)

set "QV_LAUNCHER=%QV_TARGET%\application\control_center\quantvex.cmd"
if not exist "%QV_LAUNCHER%" (
  echo Sorry, QuantVex could not locate its permanent Setup launcher after relocation.
  echo Inspect both folders before retrying.
  exit /b 4
)

rem Place a retryable bootstrap in the relocated project root before Setup.
copy /Y "%~f0" "%QV_TARGET%\setup.cmd" >nul
if errorlevel 1 (
  echo Sorry, QuantVex could not prepare the relocated Setup launcher.
  echo The original source folder has been kept for recovery.
  exit /b 4
)

call "%QV_LAUNCHER%" setup
set "QV_SETUP_RESULT=%ERRORLEVEL%"
if not "%QV_SETUP_RESULT%"=="0" (
  echo.
  echo Sorry, QuantVex Setup could not be completed. Please try again.
  echo You can retry by running "%QV_TARGET%\setup.cmd".
  exit /b %QV_SETUP_RESULT%
)

rem First-run launchers are removed only after Setup succeeds.
for %%F in (setup setup.cmd setup.ps1) do if exist "%QV_TARGET%\%%F" del /F /Q "%QV_TARGET%\%%F" >nul 2>&1
start "" /b cmd.exe /d /c "ping -n 2 127.0.0.1 >nul & rmdir /S /Q ""%QV_SOURCE%"" >nul 2>&1"

echo.
echo QuantVex setup completed successfully.
exit /b 0
