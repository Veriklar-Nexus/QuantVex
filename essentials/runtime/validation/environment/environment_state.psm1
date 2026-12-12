function Test-QVEnvironmentStateIdentity {
param([Parameter(Mandatory)][string]$StatePath,[Parameter(Mandatory)][string]$ProjectId,[Parameter(Mandatory)][string]$ProjectRoot,[Parameter(Mandatory)][string]$Platform)
if (-not (Test-Path -LiteralPath $StatePath -PathType Leaf)) { return $false }
try { $state=Get-Content -LiteralPath $StatePath -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop; return ([string]$state.project_id -eq $ProjectId -and [string]$state.project_root -eq $ProjectRoot -and [string]$state.platform -eq $Platform) } catch { return $false }
}
function Test-QVEnvironmentState {
param([Parameter(Mandatory)][string]$StatePath,[Parameter(Mandatory)][string]$ProjectId,[Parameter(Mandatory)][string]$ProjectRoot,[Parameter(Mandatory)][string]$Platform,[Parameter(Mandatory)][string]$ProductVersion,[Parameter(Mandatory)][string]$PythonVersion,[Parameter(Mandatory)][string]$UvVersion,[Parameter(Mandatory)][string]$LockPath,[Parameter(Mandatory)][string]$ExpectedVenv,[Parameter(Mandatory)][string]$ExpectedLockfile)
if (-not (Test-Path -LiteralPath $StatePath -PathType Leaf) -or -not (Test-Path -LiteralPath $LockPath -PathType Leaf)) { return $false }
try {
$s=Get-Content -LiteralPath $StatePath -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
$l=Get-Item -LiteralPath $LockPath -ErrorAction Stop
$t=([DateTimeOffset]$l.LastWriteTimeUtc).ToUnixTimeSeconds()
return ($s.schema_version -eq 2 -and [string]$s.project_id -eq $ProjectId -and [IO.Path]::GetFullPath([string]$s.project_root) -eq [IO.Path]::GetFullPath($ProjectRoot) -and [string]$s.platform -eq $Platform -and [string]$s.product_version -eq $ProductVersion -and [string]$s.python_version -eq $PythonVersion -and [string]$s.uv_version -eq $UvVersion -and [string]$s.venv -eq $ExpectedVenv -and [string]$s.lockfile -eq $ExpectedLockfile -and [long]$s.lockfile_size -eq [long]$l.Length -and [long]$s.lockfile_mtime -eq [long]$t)
} catch { return $false }
}
Export-ModuleMember -Function Test-QVEnvironmentStateIdentity,Test-QVEnvironmentState
