$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$Launcher = Join-Path $ProjectRoot "application\control_center\quantvex.cmd"
if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot "README.md")) -or
    -not (Test-Path -LiteralPath $Launcher)) {
    Write-Output "Sorry, this setup launcher could not find a complete QuantVex installation."
    exit 2
}
& $Launcher setup
exit $LASTEXITCODE
