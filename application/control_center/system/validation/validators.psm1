# Read-only native validators shared by Setup, Doctor, and other PowerShell callers.

function Test-QVSystemInfo {
    param(
        [Parameter(Mandatory)][string]$Path,
        [Parameter(Mandatory)][string]$CurrentOS,
        [Parameter(Mandatory)][string]$CurrentArchitecture,
        [Parameter(Mandatory)][string]$CurrentOSVersion,
        [Parameter(Mandatory)][string]$CurrentExecutionEnvironment
    )
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    try {
        $saved = Get-Content -LiteralPath $Path -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
        if ($saved.schema_version -ne 1 -or $saved.status -ne 'success' -or
            $saved.stage -ne 'system_detection' -or $null -eq $saved.data) { return $false }
        foreach ($field in @('os', 'architecture', 'os_version', 'execution_environment', 'platform')) {
            if ([string]::IsNullOrWhiteSpace([string]$saved.data.$field)) { return $false }
        }
        if ($saved.data.os -ne $CurrentOS -or
            $saved.data.architecture -ne $CurrentArchitecture -or
            $saved.data.os_version -ne $CurrentOSVersion -or
            $saved.data.execution_environment -ne $CurrentExecutionEnvironment -or
            $saved.data.platform -ne "$($saved.data.os)-$($saved.data.architecture)") { return $false }
        $supported = @('macos-x86_64', 'macos-arm64', 'linux-x86_64', 'linux-arm64', 'windows-x86_64', 'windows-arm64')
        return ($saved.data.platform -in $supported)
    } catch { return $false }
}

function Test-QVProjectRegistration {
    param([Parameter(Mandatory)][string]$Path, [Parameter(Mandatory)][string]$ProjectRoot)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    try {
        $saved = Get-Content -LiteralPath $Path -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
        $parsed = [Guid]::Empty
        if ($saved.schema_version -ne 1 -or
            -not [Guid]::TryParse([string]$saved.project_id, [ref]$parsed) -or
            [string]::IsNullOrWhiteSpace([string]$saved.project_location)) { return $false }
        return ([IO.Path]::GetFullPath([string]$saved.project_location) -eq [IO.Path]::GetFullPath($ProjectRoot))
    } catch { return $false }
}

Export-ModuleMember -Function Test-QVSystemInfo, Test-QVProjectRegistration
