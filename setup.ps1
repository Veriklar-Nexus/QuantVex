$ErrorActionPreference = "Stop"

# Keep one implementation of relocation and first-run cleanup for both
# Windows entry points so their behavior cannot drift apart.
$CmdLauncher = Join-Path $PSScriptRoot "setup.cmd"
if (-not (Test-Path -LiteralPath $CmdLauncher -PathType Leaf)) {
    Write-Output "Sorry, the QuantVex Windows setup launcher is missing."
    exit 2
}

& $CmdLauncher
exit $LASTEXITCODE
