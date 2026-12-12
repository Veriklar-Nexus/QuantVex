# Read-only validators for the managed QuantVex runtime and environment.

function Test-QVExecutableVersion {
    param([Parameter(Mandatory)][string]$Path, [Parameter(Mandatory)][string]$ExpectedVersion)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    try {
        $old = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        $output = & $Path --version 2>$null
        $code = $LASTEXITCODE
        $ErrorActionPreference = $old
        return ($code -eq 0 -and (($output | Select-Object -First 1).ToString().Trim() -like "uv $ExpectedVersion*"))
    } catch {
        $ErrorActionPreference = 'Stop'
        return $false
    }
}

function Test-QVPythonRuntime {
    param([Parameter(Mandatory)][string]$Path, [Parameter(Mandatory)][string]$ExpectedVersion)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    try {
        $output = & $Path -B -c 'import platform; print(platform.python_version())' 2>$null
        return ($LASTEXITCODE -eq 0 -and (($output | Select-Object -Last 1).ToString().Trim() -eq $ExpectedVersion))
    } catch { return $false }
}

function Test-QVVirtualEnvironment {
    param(
        [Parameter(Mandatory)][string]$PythonPath,
        [Parameter(Mandatory)][string]$ExpectedVersion,
        [Parameter(Mandatory)][string]$ManagedPythonRoot
    )
    if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) { return $false }
    try {
        $output = & $PythonPath -B -c 'import sys,platform; print(platform.python_version()); print(sys.base_prefix)' 2>$null
        if ($LASTEXITCODE -ne 0 -or $output.Count -lt 2) { return $false }
        $base = [IO.Path]::GetFullPath($output[1].ToString().Trim())
        $managed = [IO.Path]::GetFullPath($ManagedPythonRoot).TrimEnd('\') + '\'
        return ($output[0].ToString().Trim() -eq $ExpectedVersion -and
            $base.StartsWith($managed, [StringComparison]::OrdinalIgnoreCase))
    } catch { return $false }
}

function Test-QVEnvironmentStateIdentity {
    param(
        [Parameter(Mandatory)][string]$StatePath,
        [Parameter(Mandatory)][string]$ProjectId,
        [Parameter(Mandatory)][string]$ProjectRoot,
        [Parameter(Mandatory)][string]$Platform
    )
    if (-not (Test-Path -LiteralPath $StatePath -PathType Leaf)) { return $false }
    try {
        $state = Get-Content -LiteralPath $StatePath -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
        return ([string]$state.project_id -eq $ProjectId -and
            [string]$state.project_root -eq $ProjectRoot -and
            [string]$state.platform -eq $Platform)
    } catch { return $false }
}

function Get-QVDependencySyncPlan {
    param(
        [Parameter(Mandatory)][string]$UvPath,
        [Parameter(Mandatory)][string]$PythonPath,
        [Parameter(Mandatory)][string]$LockPath
    )
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $output = & $UvPath pip sync --dry-run --python $PythonPath $LockPath 2>&1
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $old }
    if ($code -ne 0) {
        throw ("Dependency validation failed: " + ($output -join ' '))
    }
    $message = ($output | Out-String).Trim()
    $needsSync = $message -notmatch '(?i)would make no changes'
    return [pscustomobject]@{ NeedsSync = $needsSync; Output = $message }
}


function Test-QVEnvironmentState {
    param(
        [Parameter(Mandatory)][string]$StatePath,
        [Parameter(Mandatory)][string]$ProjectId,
        [Parameter(Mandatory)][string]$ProjectRoot,
        [Parameter(Mandatory)][string]$Platform,
        [Parameter(Mandatory)][string]$ProductVersion,
        [Parameter(Mandatory)][string]$PythonVersion,
        [Parameter(Mandatory)][string]$UvVersion,
        [Parameter(Mandatory)][string]$LockPath,
        [Parameter(Mandatory)][string]$ExpectedVenv,
        [Parameter(Mandatory)][string]$ExpectedLockfile
    )
    if (-not (Test-Path -LiteralPath $StatePath -PathType Leaf) -or
        -not (Test-Path -LiteralPath $LockPath -PathType Leaf)) { return $false }
    try {
        $state = Get-Content -LiteralPath $StatePath -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
        $lock = Get-Item -LiteralPath $LockPath -ErrorAction Stop
        $lockMtime = ([DateTimeOffset]$lock.LastWriteTimeUtc).ToUnixTimeSeconds()
        return (
            $state.schema_version -eq 2 -and
            [string]$state.project_id -eq $ProjectId -and
            [IO.Path]::GetFullPath([string]$state.project_root) -eq [IO.Path]::GetFullPath($ProjectRoot) -and
            [string]$state.platform -eq $Platform -and
            [string]$state.product_version -eq $ProductVersion -and
            [string]$state.python_version -eq $PythonVersion -and
            [string]$state.uv_version -eq $UvVersion -and
            [string]$state.venv -eq $ExpectedVenv -and
            [string]$state.lockfile -eq $ExpectedLockfile -and
            [long]$state.lockfile_size -eq [long]$lock.Length -and
            [long]$state.lockfile_mtime -eq [long]$lockMtime
        )
    } catch { return $false }
}

Export-ModuleMember -Function Test-QVExecutableVersion, Test-QVPythonRuntime, Test-QVVirtualEnvironment, Test-QVEnvironmentStateIdentity, Test-QVEnvironmentState, Get-QVDependencySyncPlan
