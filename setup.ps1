$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$Launcher = Join-Path $ProjectRoot "application\control_center\quantvex.cmd"
if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot "README.md")) -or
    -not (Test-Path -LiteralPath $Launcher)) {
    Write-Output "Sorry, this setup launcher could not find a complete QuantVex installation."
    exit 2
}
& $Launcher setup
$SetupResult = $LASTEXITCODE

# Keep launchers only in the explicitly marked local developer workspace.
$DevelopmentMarker = Join-Path $ProjectRoot ".git\quantvex-development"
if ($SetupResult -eq 0 -and -not (Test-Path -LiteralPath $DevelopmentMarker)) {
    foreach ($Name in @("setup", "setup.cmd", "setup.ps1")) {
        $Path = Join-Path $ProjectRoot $Name
        if (Test-Path -LiteralPath $Path) {
            Remove-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
        }
    }
}

exit $SetupResult
