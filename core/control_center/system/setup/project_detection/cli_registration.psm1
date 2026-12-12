# QuantVex per-user CLI command registration.
function Register-QVCLI {
    param([Parameter(Mandatory)][hashtable]$Context)
    try {
        $projectRoot = [IO.Path]::GetFullPath([string]$Context.project_root)
        $registrationPath = [string]$Context.registration_path
        if ([string]::IsNullOrWhiteSpace($projectRoot) -or [string]::IsNullOrWhiteSpace($registrationPath)) {
            throw 'Project root and CLI registration path are required.'
        }

        $oldRoot = $null
        if (Test-Path -LiteralPath $registrationPath -PathType Leaf) {
            try {
                $saved = Get-Content -LiteralPath $registrationPath -Raw | ConvertFrom-Json
                $oldRoot = [string]$saved.project_root
            } catch { $oldRoot = $null }
        }

        $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        $entries = @()
        if (-not [string]::IsNullOrWhiteSpace($userPath)) {
            $entries = @($userPath -split ';' | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
        }

        if (-not [string]::IsNullOrWhiteSpace($oldRoot) -and
            -not [string]::Equals($oldRoot, $projectRoot, [StringComparison]::OrdinalIgnoreCase) -and
            -not (Test-Path -LiteralPath $oldRoot -PathType Container)) {
            $entries = @($entries | Where-Object {
                -not [string]::Equals($_.TrimEnd('\'), $oldRoot.TrimEnd('\'), [StringComparison]::OrdinalIgnoreCase)
            })
        }

        $alreadyRegistered = @($entries | Where-Object {
            [string]::Equals($_.TrimEnd('\'), $projectRoot.TrimEnd('\'), [StringComparison]::OrdinalIgnoreCase)
        }).Count -gt 0
        if (-not $alreadyRegistered) { $entries = @($projectRoot) + $entries }

        $newUserPath = $entries -join ';'
        [Environment]::SetEnvironmentVariable('Path', $newUserPath, 'User')
        $env:Path = "$projectRoot;$env:Path"

        $registration = [ordered]@{
            schema_version = 1
            command = 'quantvex'
            project_root = $projectRoot
            integration_type = 'user_path'
            integration_path = $projectRoot
        }
        $directory = Split-Path -Parent $registrationPath
        if (-not (Test-Path -LiteralPath $directory -PathType Container)) {
            New-Item -ItemType Directory -Path $directory -Force | Out-Null
        }
        $temporaryPath = "$registrationPath.$PID.tmp"
        [IO.File]::WriteAllText(
            $temporaryPath,
            ($registration | ConvertTo-Json -Depth 4),
            [Text.UTF8Encoding]::new($false)
        )
        Move-Item -LiteralPath $temporaryPath -Destination $registrationPath -Force

        return [pscustomobject]@{ status = 'success'; integration_type = 'user_path'; integration_path = $projectRoot }
    }
    catch {
        return [pscustomobject]@{ status = 'error'; errors = @($_.Exception.Message) }
    }
}
Export-ModuleMember -Function Register-QVCLI
