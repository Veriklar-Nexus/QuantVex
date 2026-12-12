# QuantVex Setup Orchestrator — native PowerShell entry point.
# Reuse saved system information only when it is valid for this host.
$ErrorActionPreference = 'Stop'

$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..\..'))
$script:QVStage = 'system identification and project registration'
trap {
    $record = $_
    try {
        $logDirectory = Join-Path $projectRoot 'data\logs'
        New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
        $logPath = Join-Path $logDirectory ("setup-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + ".log")
        @(
            "Timestamp: $([DateTime]::UtcNow.ToString('o'))"
            "Stage: $script:QVStage"
            "Component: \core\control_center\system\setup\setup.ps1"
            "Error: $($record | Out-String)"
            "Stack: $($record.ScriptStackTrace)"
        ) | Set-Content -LiteralPath $logPath -Encoding UTF8
    } catch { }
    Write-Host "Sorry, there was an issue in \core\control_center\system\setup\setup.ps1." -ForegroundColor Red
    Write-Host "Detailed error information has been saved to the QuantVex setup log." -ForegroundColor DarkGray
    exit 1
}
$registrationDirectory = Join-Path $projectRoot 'data\registration'
$systemInfoPath = Join-Path $registrationDirectory 'system_info.json'
$validatorModulePath = Join-Path $PSScriptRoot '..\validation\validators.psm1'
if (-not (Test-Path -LiteralPath $validatorModulePath -PathType Leaf)) { throw 'QuantVex system validation module is missing.' }
Import-Module $validatorModulePath -Force

function Get-QVHostOS {
    if ([System.Runtime.InteropServices.RuntimeInformation]::IsOSPlatform([System.Runtime.InteropServices.OSPlatform]::OSX)) {
        return 'macos'
    }
    elseif ([System.Runtime.InteropServices.RuntimeInformation]::IsOSPlatform([System.Runtime.InteropServices.OSPlatform]::Linux)) {
        return 'linux'
    }
    elseif ([System.Runtime.InteropServices.RuntimeInformation]::IsOSPlatform([System.Runtime.InteropServices.OSPlatform]::Windows)) {
        return 'windows'
    }
    return $null
}

function Get-QVHostArchitecture {
    $raw = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString().ToLowerInvariant()
    switch ($raw) {
        'x64' { return 'x86_64' }
        'arm64' { return 'arm64' }
        default { return $raw }
    }
}

function Get-QVHostOSVersion {
    param([string]$CurrentOS)
    if ($CurrentOS -eq 'macos' -and (Get-Command sw_vers -ErrorAction SilentlyContinue)) {
        $version = (& sw_vers -productVersion 2>$null | Out-String).Trim()
    }
    elseif ($CurrentOS -eq 'linux') {
        $version = (& uname -r 2>$null | Out-String).Trim()
    }
    else {
        $version = [Environment]::OSVersion.Version.ToString()
    }
    if ([string]::IsNullOrWhiteSpace($version)) { return 'unknown' }
    return $version
}

function Get-QVHostExecutionEnvironment {
    param([string]$CurrentOS)
    if ($CurrentOS -eq 'linux' -and (
        $env:WSL_INTEROP -or
        ((Test-Path -LiteralPath '/proc/version') -and
         (Select-String -Path '/proc/version' -Pattern 'microsoft|wsl' -Quiet))
    )) { return 'wsl' }
    return 'native'
}

$currentOS = Get-QVHostOS
if ($null -eq $currentOS) {
    throw 'Unable to identify a supported operating system.'
}

$currentArchitecture = Get-QVHostArchitecture
$currentOSVersion = Get-QVHostOSVersion -CurrentOS $currentOS
$currentExecutionEnvironment = Get-QVHostExecutionEnvironment -CurrentOS $currentOS
$systemInfoValid = Test-QVSystemInfo -Path $systemInfoPath -CurrentOS $currentOS -CurrentArchitecture $currentArchitecture -CurrentOSVersion $currentOSVersion -CurrentExecutionEnvironment $currentExecutionEnvironment
if ($systemInfoValid) {

}
else {


    $modulePath = Join-Path $PSScriptRoot 'system_detection\system_detection.psm1'
    if (-not (Test-Path -LiteralPath $modulePath -PathType Leaf)) {
        Write-Error 'QuantVex system detection module is missing.'
        exit 2
    }

    Import-Module $modulePath -Force
    $result = Get-QVSystemInfo -Context @{}

    if ($result.schema_version -ne 1 -or $result.status -ne 'success') {
        throw ("System identification failed: " + ($result.errors -join '; '))
    }

    try {
        if (-not (Test-Path -LiteralPath $registrationDirectory -PathType Container)) {
            New-Item -ItemType Directory -Path $registrationDirectory -Force | Out-Null
        }
        $temporaryPath = "$systemInfoPath.tmp"
        $json = $result | ConvertTo-Json -Depth 10
        Set-Content -LiteralPath $temporaryPath -Value $json -Encoding UTF8
        Move-Item -LiteralPath $temporaryPath -Destination $systemInfoPath -Force
    }
    catch {
        throw ("Could not save system information: " + $_.Exception.Message)
    }
}

$projectRegistrationModulePath = Join-Path $PSScriptRoot 'project_detection\project_registration.psm1'
if (-not (Test-Path -LiteralPath $projectRegistrationModulePath -PathType Leaf)) {
    throw 'QuantVex project registration module is missing.'
}

Import-Module $projectRegistrationModulePath -Force
$projectRegistration = Register-QVProject -Context @{
    project_root = $projectRoot
    registration_path = (Join-Path $registrationDirectory 'registration.json')
}
if ($projectRegistration.status -ne 'success') {
    throw ("Project registration failed: " + ($projectRegistration.errors -join '; '))
}
$registrationPath = Join-Path $registrationDirectory 'registration.json'
if (-not (Test-QVProjectRegistration -Path $registrationPath -ProjectRoot $projectRoot)) {
    throw 'Project registration failed its read-only validation.'
}

$cliRegistrationModulePath = Join-Path $PSScriptRoot 'project_detection\cli_registration.psm1'
if (-not (Test-Path -LiteralPath $cliRegistrationModulePath -PathType Leaf)) {
    throw 'QuantVex CLI registration module is missing.'
}
Import-Module $cliRegistrationModulePath -Force
$cliRegistration = Register-QVCLI -Context @{
    project_root = $projectRoot
    registration_path = (Join-Path $registrationDirectory 'cli_registration.json')
}
if ($cliRegistration.status -ne 'success') {
    throw ("QuantVex CLI command registration failed: " + ($cliRegistration.errors -join '; '))
}

Write-Host "Let's get QuantVex ready..." -ForegroundColor Cyan
$check = [string][char]0x2713
Write-Host ("$check System identified") -ForegroundColor Green
Write-Host ("$check Project registered") -ForegroundColor Green
Write-Host ("$check CLI command registered") -ForegroundColor Green
exit 0
