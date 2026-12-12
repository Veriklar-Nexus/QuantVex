# QuantVex system detection module.
# Every public function returns the QV result contract:
# { schema_version, status, stage, data, errors }

function New-QVResult {
    param(
        [Parameter(Mandatory)][ValidateSet('success', 'error')][string]$Status,
        [Parameter(Mandatory)][string]$Stage,
        [hashtable]$Data = @{},
        [string[]]$Errors = @()
    )
    return [pscustomobject]@{
        schema_version = 1
        status = $Status
        stage = $Stage
        data = $Data
        errors = @($Errors)
    }
}

function Get-QVOperatingSystem {
    param([hashtable]$Context = @{})

    # Check in the required order and stop at the first successful match.
    $os = $null
    if ([System.Runtime.InteropServices.RuntimeInformation]::IsOSPlatform(
        [System.Runtime.InteropServices.OSPlatform]::OSX
    )) {
        $os = 'macos'
    }
    elseif ([System.Runtime.InteropServices.RuntimeInformation]::IsOSPlatform(
        [System.Runtime.InteropServices.OSPlatform]::Linux
    )) {
        $os = 'linux'
    }
    elseif ([System.Runtime.InteropServices.RuntimeInformation]::IsOSPlatform(
        [System.Runtime.InteropServices.OSPlatform]::Windows
    )) {
        $os = 'windows'
    }

    if ($null -eq $os) {
        return New-QVResult -Status 'error' -Stage 'system_detection.operating_system' -Errors @('Unable to identify a supported operating system.')
    }

    return New-QVResult -Status 'success' -Stage 'system_detection.operating_system' -Data @{
        os = $os
    }
}

function Get-QVArchitecture {
    param([hashtable]$Context = @{})
    $raw = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString().ToLowerInvariant()
    $architecture = switch ($raw) {
        'x64'   { 'x86_64' }
        'arm64' { 'arm64' }
        default { $raw }
    }
    if ($architecture -notin @('x86_64', 'arm64')) {
        return New-QVResult -Status 'error' -Stage 'system_detection.architecture' -Errors @("Unsupported architecture: $raw")
    }
    return New-QVResult -Status 'success' -Stage 'system_detection.architecture' -Data @{
        architecture = $architecture
    }
}

function Get-QVOSVersion {
    param([hashtable]$Context = @{})
    $os = $Context.os
    if ($os -eq 'macos' -and (Get-Command sw_vers -ErrorAction SilentlyContinue)) {
        $version = (& sw_vers -productVersion 2>$null | Out-String).Trim()
    }
    elseif ($os -eq 'linux') {
        $version = (& uname -r 2>$null | Out-String).Trim()
    }
    else {
        $version = [Environment]::OSVersion.Version.ToString()
    }

    if ([string]::IsNullOrWhiteSpace($version)) { $version = 'unknown' }
    return New-QVResult -Status 'success' -Stage 'system_detection.os_version' -Data @{
        os_version = $version
    }
}

function Get-QVExecutionEnvironment {
    param([hashtable]$Context = @{})
    $os = $Context.os
    $environment = 'native'
    if ($os -eq 'linux' -and (
        $env:WSL_INTEROP -or
        ((Test-Path -LiteralPath '/proc/version') -and
         (Select-String -Path '/proc/version' -Pattern 'microsoft|wsl' -Quiet))
    )) {
        $environment = 'wsl'
    }
    return New-QVResult -Status 'success' -Stage 'system_detection.execution_environment' -Data @{
        execution_environment = $environment
    }
}

function Get-QVSystemInfo {
    param([hashtable]$Context = @{})

    $osResult = Get-QVOperatingSystem -Context $Context
    if ($osResult.status -ne 'success') { return $osResult }

    $os = $osResult.data.os
    $osContext = @{ os = $os }
    $architectureResult = Get-QVArchitecture -Context $osContext
    $versionResult = Get-QVOSVersion -Context $osContext
    $executionResult = Get-QVExecutionEnvironment -Context $osContext

    $results = @($architectureResult, $versionResult, $executionResult)
    $errors = @($results | Where-Object status -ne 'success' | ForEach-Object { $_.errors })
    if ($errors.Count -gt 0) {
        return New-QVResult -Status 'error' -Stage 'system_detection' -Errors $errors
    }

    $architecture = $architectureResult.data.architecture
    $platform = "$os-$architecture"
    $supported = @(
        'macos-x86_64', 'macos-arm64',
        'linux-x86_64', 'linux-arm64',
        'windows-x86_64', 'windows-arm64'
    )
    if ($platform -notin $supported) {
        return New-QVResult -Status 'error' -Stage 'system_detection' -Data @{
            os = $os
            architecture = $architecture
            platform = $platform
        } -Errors @("Unsupported platform: $platform")
    }

    return New-QVResult -Status 'success' -Stage 'system_detection' -Data @{
        os = $os
        architecture = $architecture
        os_version = $versionResult.data.os_version
        execution_environment = $executionResult.data.execution_environment
        platform = $platform
    }
}
