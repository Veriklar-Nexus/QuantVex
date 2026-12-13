# QuantVex native Windows launcher.
# Command validation and readiness checks are barriers; only setup may prepare or repair.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..'))
$envRoot = Join-Path $root 'essentials\runtime'
$bootstrap = Join-Path $envRoot 'bootstrap.ps1'
$cli = Join-Path $root 'core\control_center\core\cli\main.py'
$statePath = Join-Path $envRoot 'state\environment.json'
# Resolve the interpreter from this project's verified environment state first.
# The bootstrap path is used only when no valid state record exists yet.
$python = Join-Path $envRoot 'environment\.venv\Scripts\python.exe'
if (Test-Path -LiteralPath $statePath -PathType Leaf) {
    try {
        $savedState = Get-Content -LiteralPath $statePath -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
        $venvRelative = [string]$savedState.venv
        if ([string]::IsNullOrWhiteSpace($venvRelative) -or [IO.Path]::IsPathRooted($venvRelative)) {
            throw 'Environment state does not contain a project-relative virtual environment.'
        }
        $venvDirectory = [IO.Path]::GetFullPath((Join-Path $root $venvRelative))
        $environmentPrefix = [IO.Path]::GetFullPath($envRoot).TrimEnd('\') + '\'
        if (-not $venvDirectory.StartsWith($environmentPrefix, [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Environment state points outside this project runtime.'
        }
        $python = Join-Path $venvDirectory 'Scripts\python.exe'
    } catch {
        # Keep the project-local bootstrap default; readiness validation reports invalid state.
    }
}
$currentDirectory = [IO.Path]::GetFullPath((Get-Location).ProviderPath)
$rootPrefix = $root.TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
if (-not [string]::Equals($currentDirectory, $root, [StringComparison]::OrdinalIgnoreCase) -and
    -not $currentDirectory.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    Write-Host 'QuantVex can only run from within its own project directory.'
    exit 2
}
$commandName = if ($args.Count -gt 0) { [string]$args[0] } else { 'help' }

# The local-only root dev/ directory is the Super Admin privilege marker.
# Route privileged utilities before normal identity recovery: reset_setup must
# be able to clear registration data without the launcher recreating it first.
if (Test-Path -LiteralPath (Join-Path $root 'dev') -PathType Container) {
    if ($commandName -eq 'reset_setup') {
        $resetScript = Join-Path $root 'dev\cli\reset_setup.ps1'
        if (Test-Path -LiteralPath $resetScript -PathType Leaf) {
            $resetArgs = @($args | Select-Object -Skip 1)
            & powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File $resetScript @resetArgs
            exit $LASTEXITCODE
        }
    }
}

# Normal startup reuses the saved platform profile. OS/architecture detection
# is reserved for first setup and targeted identity recovery.
$identityValid = $false
$systemInfoPath = Join-Path $root 'data\registration\system_info.json'
$registrationPath = Join-Path $root 'data\registration\registration.json'
try {
    $profile = Get-Content -LiteralPath $systemInfoPath -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
    $registration = Get-Content -LiteralPath $registrationPath -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
    $platformOS = [string]$profile.data.os
    $platformArchitecture = [string]$profile.data.architecture
    $platform = [string]$profile.data.platform
    $savedRoot = [IO.Path]::GetFullPath([string]$registration.project_location)
    $identityValid = (
        $profile.schema_version -eq 1 -and
        $profile.status -eq 'success' -and
        $profile.stage -eq 'system_detection' -and
        $platformOS -eq 'windows' -and
        $platformArchitecture -in @('x86_64', 'arm64') -and
        $platform -eq "$platformOS-$platformArchitecture" -and
        $registration.schema_version -eq 1 -and
        [Guid]::TryParse([string]$registration.project_id, [ref]([Guid]::Empty)) -and
        [string]::Equals($savedRoot, $root, [StringComparison]::OrdinalIgnoreCase)
    )
} catch {
    $identityValid = $false
}
if (-not $identityValid) {
    $identityHelper = Join-Path $root 'core\launcher\identity\ensure_identity.ps1'
    if (-not (Test-Path -LiteralPath $identityHelper -PathType Leaf)) {
        Write-Host 'QuantVex project identity helper is missing.'
        exit 2
    }
    & powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $identityHelper -ProjectRoot $root
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
$validCommands = @('help', 'version', 'setup', 'start', 'doctor', 'update')

function Write-QVUnknownCommand {
    Write-Host "Oops! I couldn't recognize that command."
    Write-Host "What you can do: Run 'quantvex help' to explore the available commands."
}
function Write-QVNotReady {
    Write-Host "Sorry! QuantVex isn't set up yet."
    Write-Host "What you can do: Run 'quantvex setup' to get it ready, then try again."
}
function Write-QVNativeDoctor {
    # Pre-Setup mode: check only prerequisites required to execute Setup.
    # Setup-created registration, host identity, runtime, and state are not prerequisites.
    $issues = [System.Collections.Generic.List[string]]::new()
    $requiredFiles = @(
        @{ Path = (Join-Path $root 'core\control_center\system\setup\setup.ps1'); Label = 'System setup orchestrator' },
        @{ Path = (Join-Path $root 'core\control_center\system\setup\system_detection\system_detection.psm1'); Label = 'System detection module' },
        @{ Path = (Join-Path $root 'core\control_center\system\setup\project_detection\project_registration.psm1'); Label = 'Project registration module' },
        @{ Path = (Join-Path $root 'core\control_center\system\validation\validators.psm1'); Label = 'System validation module' },
        @{ Path = (Join-Path $envRoot 'validation\tools\executable_version.psm1'); Label = 'Executable version validator' },
        @{ Path = (Join-Path $envRoot 'validation\python\python_runtime.psm1'); Label = 'Python runtime validator' },
        @{ Path = (Join-Path $envRoot 'validation\python\virtual_environment.psm1'); Label = 'Virtual environment validator' },
        @{ Path = (Join-Path $envRoot 'validation\environment\environment_state.psm1'); Label = 'Environment state validator' },
        @{ Path = (Join-Path $envRoot 'validation\environment\dependency_sync.psm1'); Label = 'Dependency synchronization validator' },
        @{ Path = $bootstrap; Label = 'Environment bootstrap' },
        @{ Path = (Join-Path $root 'core\control_center\app\version.json'); Label = 'Product version metadata' }
    )
    foreach ($item in $requiredFiles) {
        if (-not (Test-Path -LiteralPath $item.Path -PathType Leaf)) { $issues.Add("$($item.Label) is missing.") }
    }

    $manifestPath = Join-Path $envRoot 'manifests\bootstrap_manifest.json'
    try {
        $manifest = Get-Content -LiteralPath $manifestPath -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
        if ($manifest.schema_version -ne 1 -or -not $manifest.python_version -or -not $manifest.uv_version -or $null -eq $manifest.uv) {
            throw 'Required pinned runtime fields are missing.'
        }
        $architecture = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString().ToLowerInvariant()
        if ($architecture -eq 'x64') { $architecture = 'x86_64' }
        $platformKey = "windows-$architecture"
        $pin = $manifest.uv.$platformKey
        if ($null -eq $pin -or -not $pin.url -or -not $pin.sha256 -or -not $pin.executable) {
            $issues.Add("Pinned uv runtime is unavailable or incomplete for $platformKey.")
        }
    } catch { $issues.Add('Pinned environment manifest is missing or invalid.') }

    $lockPath = Join-Path $envRoot 'manifests\application-requirements.lock'
    if (-not (Test-Path -LiteralPath $lockPath -PathType Leaf)) {
        $issues.Add('Dependency lockfile is missing.')
    } elseif ((Get-Item -LiteralPath $lockPath).Length -eq 0) {
        $issues.Add('Dependency lockfile is empty.')
    }
    foreach ($requiredCommand in @('Invoke-WebRequest', 'Expand-Archive')) {
        if (-not (Get-Command $requiredCommand -ErrorAction SilentlyContinue)) {
            $issues.Add("Required PowerShell command '$requiredCommand' is unavailable.")
        }
    }

    if ($issues.Count -eq 0) {
        Write-Host "Doctor didn't find any errors so far."
        Write-Host "What you can do: Run 'quantvex setup' to get it ready."
        return $true
    }
    foreach ($issue in $issues) { Write-Host "  - $issue" }
    Write-Host ''
    Write-Host "What you can do: Fix the reported prerequisite issue(s), then run 'quantvex setup'."
    return $false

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
    Write-Host '  quantvex start      Start QuantVex.'
    Write-Host '  quantvex doctor     Diagnose Setup readiness and issues.'
    Write-Host '  quantvex update     Choose Release or Main and check for updates.'
    exit 0
}

if ($commandName -eq 'setup') {
    # First test whether an existing installation is already healthy. This
    # check is read-only and must run before any Setup progress is displayed.
    if ((Test-Path -LiteralPath $python -PathType Leaf) -and
        (Test-Path -LiteralPath $cli -PathType Leaf)) {
        try {
            & $python -B $cli --check-awake 2>$null
            if ($LASTEXITCODE -eq 0) { exit 0 }
        } catch {
            # An unusable or incomplete runtime falls through to Setup recovery.
        }
    }

    Write-Host "Let's get QuantVex ready..." -ForegroundColor Cyan
    # Identity and registration are refreshed only when Setup must prepare
    # or recover the installation, never on the healthy fast path.
    $setupOrchestrator = Join-Path $root 'core\control_center\system\setup\setup.ps1'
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


$stateExists = Test-Path -LiteralPath $statePath -PathType Leaf
if (-not $stateExists -and $commandName -ne 'doctor') { Write-QVNotReady; exit 2 }

$pythonUsable = $false
if ((Test-Path -LiteralPath $python -PathType Leaf) -and (Test-Path -LiteralPath $cli -PathType Leaf)) {
    & $python -B -c 'import sys' 2>$null
    $pythonUsable = ($LASTEXITCODE -eq 0)
}
if ($commandName -eq 'doctor' -and -not $stateExists) {
    $nativeDoctorReady = Write-QVNativeDoctor
    if ($nativeDoctorReady) { exit 0 }
    exit 2
}
if ($commandName -eq 'doctor' -and $stateExists -and -not $pythonUsable) {
    Write-Host '✗ Setup'
    Write-Host '  - The prepared project environment is unavailable or incomplete.'
    Write-Host ''
    Write-Host "What you can do: Run 'quantvex setup' to repair the project environment."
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
