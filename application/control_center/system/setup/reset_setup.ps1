[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'Medium')]
param()

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..\..'))
$environmentRoot = Join-Path $projectRoot 'application\environment'
$pythonRoot = Join-Path $environmentRoot 'python'

function Reset-QuantVexSetup {
    [CmdletBinding(SupportsShouldProcess = $true)]
    param()

    $targets = @(
        (Join-Path $environmentRoot '.venv'),
        (Join-Path $environmentRoot 'packages'),
        (Join-Path $environmentRoot 'tools'),
        (Join-Path $environmentRoot 'temp'),
        (Join-Path $environmentRoot 'xdg'),
        (Join-Path $environmentRoot 'state'),
        (Join-Path $projectRoot 'data\logs'),
        (Join-Path $projectRoot 'data\registration\registration.json'),
        (Join-Path $projectRoot 'data\registration\system_info.json')
    )

    foreach ($target in $targets) {
        if (Test-Path -LiteralPath $target) {
            if ($PSCmdlet.ShouldProcess($target, 'Remove generated setup data')) {
                Remove-Item -LiteralPath $target -Recurse -Force
                Write-Host ('Removed ' + $target.Substring($projectRoot.Length)) -ForegroundColor DarkGray
            }
        }
    }

    if (Test-Path -LiteralPath $pythonRoot) {
        Get-ChildItem -LiteralPath $pythonRoot -Force |
            Where-Object { $_.Name -ne '.gitignore' } |
            ForEach-Object {
                if ($PSCmdlet.ShouldProcess($_.FullName, 'Remove downloaded Python runtime data')) {
                    Remove-Item -LiteralPath $_.FullName -Recurse -Force
                }
            }
        Write-Host 'Cleared downloaded Python runtime; preserved python/.gitignore.' -ForegroundColor DarkGray
    }

    Write-Host 'QuantVex setup data has been reset.' -ForegroundColor Green
}

Reset-QuantVexSetup
