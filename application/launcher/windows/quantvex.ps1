# QuantVex native Windows launcher. Relocation is repaired before Python CLI startup.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..'))
$script:QVStage = 'launcher'
trap {
    $record = $_
    try {
        $logDirectory = Join-Path $root 'data\logs'
        New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
        $logPath = Join-Path $logDirectory ("setup-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + ".log")
        @(
            "Timestamp: $([DateTime]::UtcNow.ToString('o'))"
            "Stage: $script:QVStage"
            "Component: \application\launcher\windows\quantvex.ps1"
            "Error: $($record | Out-String)"
            "Stack: $($record.ScriptStackTrace)"
        ) | Set-Content -LiteralPath $logPath -Encoding UTF8
    } catch { }
    Write-Host "Sorry, there was an issue in \application\launcher\windows\quantvex.ps1." -ForegroundColor Red
    Write-Host "Detailed error information has been saved to the QuantVex setup log." -ForegroundColor DarkGray
    exit 1
}
$envRoot = Join-Path $root 'application\environment'
$bootstrap = Join-Path $envRoot 'bootstrap.ps1'
$cli = Join-Path $root 'application\control_center\core\cli\main.py'
$python = Join-Path $envRoot '.venv\Scripts\python.exe'
$pythonRoot = Join-Path $envRoot 'python'
$statePath = Join-Path $envRoot 'state\environment.json'
$commandName = if ($args.Count -gt 0) { [string]$args[0] } else { 'help' }
$validCommands = @('help', 'version', 'awaken', 'reset_setup', 'status')
function Write-QVUnknownCommand {
    Write-Host "Oops! I couldn't recognize that command."
    Write-Host "What you can do: Run 'quantvex help' to explore the available commands."
}
if ($commandName -notin $validCommands -and $commandName -notin @('--help', '-h')) {
    Write-QVUnknownCommand
    exit 2
}
function Write-QVHelp {
    Write-Host 'QuantVex - Local-first Multi-Minds AI Platform'
    Write-Host "Welcome! Let's explore my minds and how to work with them."
    Write-Host ''
    Write-Host 'Getting started:'
    Write-Host "  Run 'quantvex awaken' to bring my minds to life."
    Write-Host "  Use 'quantvex status' to check that my home is ready."
    Write-Host ''
    Write-Host 'Usage:'
    Write-Host '  quantvex <command>'
    Write-Host ''
    Write-Host 'Available commands:'
    Write-Host '  quantvex help          Show available commands.'
    Write-Host '  quantvex version       Show the installed product version.'
    Write-Host '  quantvex awaken        Awaken the QuantVex Minds.'
    Write-Host '  quantvex status        Show current system status.'

}
if ($commandName -in @('help', '--help', '-h')) {
    Write-QVHelp
    exit 0
}
if ($commandName -eq 'version') {
    $versionPath = Join-Path $root 'application\control_center\app\version.json'
    try {
        $versionData = Get-Content -LiteralPath $versionPath -Raw | ConvertFrom-Json -ErrorAction Stop
        if (-not $versionData.version -or -not $versionData.release_stage -or -not $versionData.channel) {
            throw 'QuantVex version metadata is incomplete.'
        }
        Write-Host ('Version:       ' + $versionData.version)
        Write-Host ('Release stage: ' + $versionData.release_stage)
        Write-Host ('Channel:       ' + $versionData.channel)
        exit 0
    } catch {
        Write-Error ('Unable to read QuantVex version metadata: ' + $_.Exception.Message)
        exit 2
    }
}
if ($commandName -eq 'awaken' -and (Test-Path -LiteralPath $python -PathType Leaf) -and (Test-Path -LiteralPath $cli -PathType Leaf)) {
    $awakeOutput = @(& $python -B $cli --check-awake 2>$null)
    if ($LASTEXITCODE -eq 0) {
        foreach ($line in $awakeOutput) { Write-Output $line }
        exit 0
    }
}
$setupOrchestrator = Join-Path $root 'application\control_center\system\setup\setup.ps1'
$resetScript = Join-Path $root 'application\control_center\system\setup\reset_setup.ps1'
function Write-QVChildFailure([string]$Component, [int]$ExitCode, [object[]]$Output) {
    try {
        $logDirectory = Join-Path $root 'data\logs'
        New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
        $logPath = Join-Path $logDirectory ("setup-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + ".log")
        @("Timestamp: $([DateTime]::UtcNow.ToString('o'))", "Component: $Component", "Exit code: $ExitCode", "Output:", ($Output | Out-String)) | Set-Content -LiteralPath $logPath -Encoding UTF8
    } catch { }
    Write-Host "Sorry, there was an issue in $Component." -ForegroundColor Red
    Write-Host "Detailed error information has been saved to the QuantVex setup log." -ForegroundColor DarkGray
    exit $ExitCode
}
function Invoke-QVChildScript([string]$ScriptPath, [string]$Component) {
    $childOutput = @(& powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $ScriptPath 2>&1)
    $childCode = $LASTEXITCODE
    if ($childCode -ne 0) { Write-QVChildFailure $Component $childCode $childOutput }
    foreach ($line in $childOutput) { Write-Output $line }
}
function Invoke-QVPythonCli([string[]]$Arguments) {
    $childOutput = @(& $python -B $cli @Arguments 2>&1)
    $childCode = $LASTEXITCODE
    if ($childCode -ne 0) { Write-QVChildFailure '\application\control_center\core\cli\main.py' $childCode $childOutput }
    foreach ($line in $childOutput) { Write-Output $line }
}
if ($commandName -eq 'reset_setup') {
    if (-not (Test-Path -LiteralPath $resetScript -PathType Leaf)) { throw 'QuantVex reset utility is missing.' }
    Invoke-QVChildScript $resetScript '\application\control_center\system\setup\reset_setup.ps1'
    exit 0
}
if ($commandName -eq 'awaken') {
    if (-not (Test-Path -LiteralPath $setupOrchestrator -PathType Leaf)) { throw 'QuantVex setup orchestrator is missing.' }
    Invoke-QVChildScript $setupOrchestrator '\application\control_center\system\setup\setup.ps1'
}
if ($commandName -notin @('help', 'awaken', 'reset_setup', 'doctor') -and -not (Test-Path -LiteralPath $statePath -PathType Leaf)) {
    Write-Host 'Oh! Sorry, QuantVex Minds are sleeping.'
    Write-Host "What you can do: Run 'quantvex awaken' to bring them to life."
    exit 2
}
$relocated = $false
$state = $null
if (Test-Path -LiteralPath $statePath -PathType Leaf) {
    try {
        $state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
$registrationPath = Join-Path $root 'data\registration\registration.json'
        $registeredProjectId = $null
        if (Test-Path -LiteralPath $registrationPath -PathType Leaf) {
            try { $registeredProjectId = [string]((Get-Content -LiteralPath $registrationPath -Raw | ConvertFrom-Json).project_id) } catch { $registeredProjectId = $null }
        }
        if (-not $registeredProjectId -or [string]$state.project_id -ne $registeredProjectId) { $relocated = $true }
        if ($state.project_root) {
            $oldRoot = [IO.Path]::GetFullPath([string]$state.project_root).TrimEnd('\')
            $newRoot = $root.TrimEnd('\')
            $relocated = $relocated -or -not [string]::Equals($oldRoot, $newRoot, [StringComparison]::OrdinalIgnoreCase)
        }
    } catch { Write-Error 'QuantVex environment state is unreadable.'; exit 2 }
}
if (-not $relocated -and -not $state.project_root -and (Test-Path -LiteralPath $python -PathType Leaf)) {
    try {
        $base = (& $python -B -c 'import sys; print(sys.base_prefix)' 2>$null).Trim()
        $relocated = ($LASTEXITCODE -ne 0) -or -not $base.StartsWith($pythonRoot, [StringComparison]::OrdinalIgnoreCase)
    } catch { $relocated = $true }
}
$pythonUsable = $false
if (-not $relocated -and (Test-Path -LiteralPath $python -PathType Leaf)) {
    & $python -B -c 'import sys' 2>$null
    $pythonUsable = ($LASTEXITCODE -eq 0)
}
if ($relocated) { Write-Host 'QuantVex relocation detected. Rebuilding its virtual environment...' -ForegroundColor Yellow }
if ($relocated) { $env:QV_FORCE_REBUILD_VENV = '1' }
if ($relocated -or -not $pythonUsable -or $commandName -eq 'awaken') {
    if (-not (Test-Path -LiteralPath $bootstrap -PathType Leaf)) { Write-Error 'QuantVex bootstrap is missing.'; exit 2 }
    Invoke-QVChildScript $bootstrap '\application\environment\bootstrap.ps1'
    $pythonUsable = $true
}
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { Write-Error 'Project virtual environment Python was not created.'; exit 2 }
if (-not (Test-Path -LiteralPath $cli -PathType Leaf)) { Write-Error 'QuantVex Python CLI is missing.'; exit 2 }
if ($relocated -or $commandName -eq 'awaken' -or $pythonUsable) {
    Invoke-QVPythonCli @args
    exit 0
}
if ($commandName -in @('help','--help','-h')) { Write-QVHelp; exit 0 }
Write-Host 'Oh! Sorry, QuantVex Minds are sleeping.'
Write-Host "What you can do: Run 'quantvex awaken' to bring them to life."
exit 2
