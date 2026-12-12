# QuantVex project registration stage.
# Reuses a Project ID when the saved Windows path identifies the same location.

function New-QVProjectRegistrationResult {
    param(
        [Parameter(Mandatory)][ValidateSet('success', 'error')][string]$Status,
        [hashtable]$Data = @{},
        [string[]]$Errors = @()
    )
    return [pscustomobject]@{
        schema_version = 1
        status = $Status
        stage = 'project_registration'
        data = $Data
        errors = @($Errors)
    }
}

function Get-QVProjectLocation {
    param([Parameter(Mandatory)][string]$ProjectRoot)

    if (-not (Test-Path -LiteralPath $ProjectRoot -PathType Container)) {
        throw "Project root does not exist: $ProjectRoot"
    }

    $resolvedPath = (Resolve-Path -LiteralPath $ProjectRoot -ErrorAction Stop).ProviderPath
    $fullPath = [IO.Path]::GetFullPath($resolvedPath)
    $pathRoot = [IO.Path]::GetPathRoot($fullPath)

    while ($fullPath.Length -gt $pathRoot.Length -and
        ($fullPath.EndsWith([IO.Path]::DirectorySeparatorChar) -or
         $fullPath.EndsWith([IO.Path]::AltDirectorySeparatorChar))) {
        $fullPath = $fullPath.Substring(0, $fullPath.Length - 1)
    }

    return $fullPath
}

function Register-QVProject {
    param([Parameter(Mandatory)][hashtable]$Context)

    try {
        $projectRoot = [string]$Context.project_root
        $registrationPath = [string]$Context.registration_path
        if ([string]::IsNullOrWhiteSpace($projectRoot) -or
            [string]::IsNullOrWhiteSpace($registrationPath)) {
            throw 'Project root and registration path are required.'
        }

        $projectLocation = Get-QVProjectLocation -ProjectRoot $projectRoot
        $existing = $null

        if (Test-Path -LiteralPath $registrationPath -PathType Leaf) {
            try {
                $candidate = Get-Content -LiteralPath $registrationPath -Raw -ErrorAction Stop |
                    ConvertFrom-Json -ErrorAction Stop
                $parsedId = [Guid]::Empty
                $validId = [Guid]::TryParse([string]$candidate.project_id, [ref]$parsedId)
                $validSchema = $candidate.schema_version -eq 1
                $validLocation = -not [string]::IsNullOrWhiteSpace([string]$candidate.project_location)

                if ($validSchema -and $validId -and $validLocation) {
                    $existing = $candidate
                }
            }
            catch {
                $existing = $null
            }
        }

        if ($null -ne $existing -and
            [string]::Equals(
                [string]$existing.project_location,
                $projectLocation,
                [StringComparison]::OrdinalIgnoreCase
            )) {
            return New-QVProjectRegistrationResult -Status 'success' -Data @{
                project_id = ([Guid]$existing.project_id).ToString('D').ToLowerInvariant()
                project_location = $projectLocation
                action = 'reused'
            }
        }

        $projectId = [Guid]::NewGuid().ToString('D').ToLowerInvariant()
        $registration = [ordered]@{
            schema_version = 1
            project_id = $projectId
            project_location = $projectLocation
        }

        $registrationDirectory = Split-Path -Parent $registrationPath
        if (-not (Test-Path -LiteralPath $registrationDirectory -PathType Container)) {
            New-Item -ItemType Directory -Path $registrationDirectory -Force -ErrorAction Stop | Out-Null
        }

        $temporaryPath = "$registrationPath.$PID.tmp"
        $json = $registration | ConvertTo-Json -Depth 5
        [IO.File]::WriteAllText($temporaryPath, $json, [Text.UTF8Encoding]::new($false))
        Move-Item -LiteralPath $temporaryPath -Destination $registrationPath -Force -ErrorAction Stop

        return New-QVProjectRegistrationResult -Status 'success' -Data @{
            project_id = $projectId
            project_location = $projectLocation
            action = 'created'
        }
    }
    catch {
        return New-QVProjectRegistrationResult -Status 'error' -Errors @($_.Exception.Message)
    }
}

Export-ModuleMember -Function Register-QVProject
