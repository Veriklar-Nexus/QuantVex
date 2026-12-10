# QuantVex PowerShell session activation.
# Dot-source this file to enable the bare "quantvex" command in this
# PowerShell session without changing the user/system PATH or any profile.
$quantVexRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..'))
if (-not (Test-Path -LiteralPath (Join-Path $quantVexRoot 'quantvex.cmd') -PathType Leaf)) {
    throw "QuantVex entry point was not found at: $quantVexRoot"
}
$pathEntries = @($env:PATH -split ';' | Where-Object { $_ })
$alreadyPresent = $false
foreach ($entry in $pathEntries) {
    try {
        if ([string]::Equals([IO.Path]::GetFullPath($entry).TrimEnd('\'), $quantVexRoot.TrimEnd('\'), [StringComparison]::OrdinalIgnoreCase)) {
            $alreadyPresent = $true
            break
        }
    } catch {}
}
if (-not $alreadyPresent) {
    $env:PATH = "$quantVexRoot;$env:PATH"
}
Remove-Variable quantVexRoot, pathEntries, alreadyPresent, entry -ErrorAction SilentlyContinue
Write-Host 'QuantVex command enabled for this PowerShell session.' -ForegroundColor Green
