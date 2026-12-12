function Test-QVExecutableVersion {
param([Parameter(Mandatory)][string]$Path,[Parameter(Mandatory)][string]$ExpectedVersion)
if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
$old=$ErrorActionPreference
try { $ErrorActionPreference='Continue'; $output=& $Path --version 2>$null; $code=$LASTEXITCODE; return ($code -eq 0 -and (($output | Select-Object -First 1).ToString().Trim() -like "uv $ExpectedVersion*")) }
catch { return $false } finally { $ErrorActionPreference=$old }
}
Export-ModuleMember -Function Test-QVExecutableVersion
