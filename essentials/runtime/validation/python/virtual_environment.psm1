function Test-QVVirtualEnvironment {
param([Parameter(Mandatory)][string]$PythonPath,[Parameter(Mandatory)][string]$ExpectedVersion,[Parameter(Mandatory)][string]$ManagedPythonRoot)
if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) { return $false }
try {
$output=& $PythonPath -B -c 'import sys,platform; print(platform.python_version()); print(sys.base_prefix)' 2>$null
if ($LASTEXITCODE -ne 0 -or $output.Count -lt 2) { return $false }
$base=[IO.Path]::GetFullPath($output[1].ToString().Trim())
$managed=[IO.Path]::GetFullPath($ManagedPythonRoot).TrimEnd('\')+'\'
return ($output[0].ToString().Trim() -eq $ExpectedVersion -and $base.StartsWith($managed,[StringComparison]::OrdinalIgnoreCase))
} catch { return $false }
}
Export-ModuleMember -Function Test-QVVirtualEnvironment
