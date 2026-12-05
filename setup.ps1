$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$Launcher = Join-Path $ProjectRoot "application\control_center\quantvex.cmd"
if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot "README.md")) -or
    -not (Test-Path -LiteralPath $Launcher)) {
    Write-Error "Run this setup launcher from a valid QuantVex project directory."
    exit 2
}
& $Launcher setup
exit $LASTEXITCODE
