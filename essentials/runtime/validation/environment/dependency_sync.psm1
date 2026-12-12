function Get-QVDependencySyncPlan {
param([Parameter(Mandatory)][string]$UvPath,[Parameter(Mandatory)][string]$PythonPath,[Parameter(Mandatory)][string]$LockPath)
$old=$ErrorActionPreference
try { $ErrorActionPreference='Continue'; $output=& $UvPath pip sync --dry-run --python $PythonPath $LockPath 2>&1; $code=$LASTEXITCODE } finally { $ErrorActionPreference=$old }
if ($code -ne 0) { throw ("Dependency validation failed: "+($output -join ' ')) }
$message=($output | Out-String).Trim()
return [pscustomobject]@{NeedsSync=($message -notmatch '(?i)would make no changes');Output=$message}
}
Export-ModuleMember -Function Get-QVDependencySyncPlan
