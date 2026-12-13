# QuantVex PowerShell session activation.
# Dot-source this file to define a session-local command without changing PATH,
# the PowerShell profile, registry, or any other project installation.
$quantVexRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..'))
$global:QuantVexEntryPoint = Join-Path $quantVexRoot 'quantvex.cmd'
if (-not (Test-Path -LiteralPath $global:QuantVexEntryPoint -PathType Leaf)) {
    throw "QuantVex entry point was not found at: $global:QuantVexEntryPoint"
}
function global:quantvex {
    & $global:QuantVexEntryPoint @args
}
Remove-Variable quantVexRoot -ErrorAction SilentlyContinue
Write-Host 'QuantVex command enabled for this PowerShell session.' -ForegroundColor Green