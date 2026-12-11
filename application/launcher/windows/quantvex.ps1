# QuantVex native Windows launcher.
# Command validation and readiness checks are barriers; only setup may prepare or repair.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..'))
$envRoot = Join-Path $root 'application\environment'
$bootstrap = Join-Path $envRoot 'bootstrap.ps1'
$cli = Join-Path $root 'application\control_center\core\cli\main.py'
$python = Join-Path $envRoot '.venv\Scripts\python.exe'
$statePath = Join-Path $envRoot 'state\environment.json'
$registrationPath = Join-Path $root 'data\registration\registration.json'
$commandName = if ($args.Count -gt 0) { [string]$args[0] } else { 'help' }
$validCommands = @('help', 'version', 'setup', 'status', 'start', 'doctor', 'reset_setup')

function Write-QVUnknownCommand {
    Write-Host "Oops! I couldn't recognize that command."
    Write-Host "What you can do: Run 'quantvex help' to explore the available commands."
}
function Write-QVNotReady {
    Write-Host "Sorry! QuantVex isn't set up yet."
    Write-Host "What you can do: Run 'quantvex setup' to get it ready, then try again."
}
function Write-QVNativeDoctor {
    $issues = [System.Collections.Generic.List[string]]::new()
    if (-not (Test-Path -LiteralPath $registrationPath -PathType Leaf)) {
        $issues.Add('Project registration is missing.')
    } else {
        try {
            $registration = Get-Content -LiteralPath $registrationPath -Raw | ConvertFrom-Json -ErrorAction Stop
            if ([string]$registration.project_location -ne $root) { $issues.Add('Project location does not match the saved registration (relocation detected).') }
            $parsed = [Guid]::Empty
            if (-not [Guid]::TryParse([string]$registration.project_id, [ref]$parsed)) { $issues.Add('Project registration UUID is invalid.') }
        } catch { $issues.Add('Project registration is unreadable or invalid.') }
    }
    if (-not (Test-Path -LiteralPath $statePath -PathType Leaf)) {
        $issues.Add('Environment verification state is missing.')
    } else {
        try {
            $state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json -ErrorAction Stop
            if ([string]$state.project_root -ne $root) { $issues.Add('Saved environment location does not match the current project location (relocation detected).') }
            if (Test-Path -LiteralPath $registrationPath -PathType Leaf) {
                if ([string]$state.project_id -ne [string]$registration.project_id) { $issues.Add('Environment and project registration identities do not match.') }
            }
        } catch { $issues.Add('Environment verification state is unreadable or invalid.') }
    }
    $systemInfoPath = Join-Path $root 'data\registration\system_info.json'
    if (-not (Test-Path -LiteralPath $systemInfoPath -PathType Leaf)) {
        $issues.Add('Saved system identification is missing.')
    } else {
        try {
            $systemInfo = Get-Content -LiteralPath $systemInfoPath -Raw | ConvertFrom-Json -ErrorAction Stop
            $currentOS = 'windows'
            $currentArch = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString().ToLowerInvariant()
            if ($currentArch -eq 'x64') { $currentArch = 'x86_64' }
            if ($systemInfo.status -ne 'success' -or $systemInfo.data.os -ne $currentOS -or
                $systemInfo.data.architecture -ne $currentArch -or $systemInfo.data.platform -ne "$currentOS-$currentArch") {
                $issues.Add('Saved system identification does not match this host.')
            }
        } catch { $issues.Add('Saved system identification is unreadable or invalid.') }
    }
    $manifestPath = Join-Path $envRoot 'manifests\bootstrap_manifest.json'
    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) { $issues.Add('Pinned environment manifest is missing.') }
    $lockPath = Join-Path $envRoot 'manifests\application-requirements.lock'
    if (-not (Test-Path -LiteralPath $lockPath -PathType Leaf)) { $issues.Add('Dependency lockfile is missing.') }
    $venvPythonHealthy = $false
    if (Test-Path -LiteralPath $python -PathType Leaf) {
        & $python -B -c 'import sys' 2>$null
        $venvPythonHealthy = ($LASTEXITCODE -eq 0)
    }
    if (-not $venvPythonHealthy) { $issues.Add('Project virtual-environment Python is missing or unhealthy.') }
    if (-not (Test-Path -LiteralPath (Join-Path $envRoot 'tools\uv\uv.exe') -PathType Leaf)) { $issues.Add('Project-local uv is missing.') }
    Write-Host ''
    Write-Host 'QuantVex Doctor - Full diagnostics'
    if ($issues.Count -eq 0) { Write-Host 'Native checks passed; Python diagnostics are unavailable.' }
    else { foreach ($issue in $issues) { Write-Host "[!] $issue" -ForegroundColor Yellow } }
    Write-Host "What you can do: Run 'quantvex setup' to prepare or repair this project."
}

if ($commandName -notin $validCommands -and $commandName -notin @('--help', '-h')) {
    Write-QVUnknownCommand
    exit 2
}
if ($commandName -in @('help', '--help', '-h')) {
    Write-Host 'QuantVex - Local-first Multi-Agent AI Platform'
    Write-Host "Welcome! I'm QuantVex. I'll help you get started."
    Write-Host ''
    Write-Host 'Getting Started:'
    Write-Host "  Run 'quantvex setup' to prepare your environment."
    Write-Host ''
    Write-Host 'Available Commands:'
    Write-Host '  quantvex help       Show available commands and usage.'
    Write-Host '  quantvex version    Show the installed QuantVex version.'
    Write-Host '  quantvex setup      Prepare or repair the project environment.'
    Write-Host '  quantvex status     Show current environment readiness.'
    Write-Host '  quantvex start      Start QuantVex.'
    Write-Host '  quantvex doctor     Run detailed system and environment diagnostics.'
    exit 0
}

if ($commandName -eq 'setup') {
    $setupOrchestrator = Join-Path $root 'application\control_center\system\setup\setup.ps1'
    if (-not (Test-Path -LiteralPath $setupOrchestrator -PathType Leaf)) { throw 'QuantVex setup orchestrator is missing.' }
    & powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $setupOrchestrator
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    if (-not (Test-Path -LiteralPath $bootstrap -PathType Leaf)) { throw 'QuantVex bootstrap is missing.' }
    & powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $bootstrap
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Project virtual environment Python was not created.' }
    if (-not (Test-Path -LiteralPath $cli -PathType Leaf)) { throw 'QuantVex Python CLI is missing.' }
    & $python -B $cli setup
    exit $LASTEXITCODE
}

if ($commandName -eq 'reset_setup') {
    if (-not (Test-Path -LiteralPath $statePath -PathType Leaf)) { Write-QVNotReady; exit 2 }
    $resetScript = Join-Path $root 'application\control_center\system\setup\reset_setup.ps1'
    if (-not (Test-Path -LiteralPath $resetScript -PathType Leaf)) { throw 'QuantVex reset utility is missing.' }
    & powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $resetScript
    exit $LASTEXITCODE
}

$stateExists = Test-Path -LiteralPath $statePath -PathType Leaf
if (-not $stateExists -and $commandName -ne 'doctor') { Write-QVNotReady; exit 2 }

$pythonUsable = $false
if ((Test-Path -LiteralPath $python -PathType Leaf) -and (Test-Path -LiteralPath $cli -PathType Leaf)) {
    & $python -B -c 'import sys' 2>$null
    $pythonUsable = ($LASTEXITCODE -eq 0)
}
if ($commandName -eq 'doctor' -and -not $pythonUsable) {
    Write-QVNativeDoctor
    exit 2
}
if (-not $pythonUsable) {
    if ($commandName -eq 'start') {
        Write-Host "QuantVex needs attention before it can start."
        Write-Host "What you can do: Run 'quantvex doctor' to diagnose the issue."
    } else {
        Write-Host "QuantVex's project environment is unavailable."
        Write-Host "What you can do: Run 'quantvex doctor' to diagnose the issue."
    }
    exit 2
}

$cliArgs = @($args)
& $python -B $cli @cliArgs
exit $LASTEXITCODE
