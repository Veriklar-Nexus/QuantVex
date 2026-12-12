function Test-QVPythonRuntime {
param([Parameter(Mandatory)][string]$Path,[Parameter(Mandatory)][string]$ExpectedVersion)
if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
try { $output=& $Path -B -c 'import platform; print(platform.python_version())' 2>$null; return ($LASTEXITCODE -eq 0 -and (($output | Select-Object -Last 1).ToString().Trim() -eq $ExpectedVersion)) } catch { return $false }
}
Export-ModuleMember -Function Test-QVPythonRuntime
