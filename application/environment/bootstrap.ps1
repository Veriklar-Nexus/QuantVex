# QuantVex environment bootstrap for native Windows.
$ErrorActionPreference = 'Stop'
# Windows PowerShell 5.1 may otherwise negotiate an older TLS protocol.
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$script:QVStage = 'runtime preparation and dependency installation'
trap {
    $record = $_
    try {
        $logDirectory = Join-Path $root 'data\logs'
        New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
        $logPath = Join-Path $logDirectory ("setup-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + ".log")
        @(
            "Timestamp: $([DateTime]::UtcNow.ToString('o'))"
            "Stage: $script:QVStage"
            "Component: \application\environment\bootstrap.ps1"
            "Error: $($record | Out-String)"
            "Stack: $($record.ScriptStackTrace)"
        ) | Set-Content -LiteralPath $logPath -Encoding UTF8
    } catch { }
    Write-Progress -Activity 'Preparing QuantVex environment' -Completed
    Write-Host "Sorry, there was an issue in \application\environment\bootstrap.ps1." -ForegroundColor Red
    Write-Host "Detailed error information has been saved to the QuantVex setup log." -ForegroundColor DarkGray
    exit 1
}
$envRoot = Join-Path $root 'application\environment'
$manifestPath = Join-Path $envRoot 'manifests\bootstrap_manifest.json'
if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) { throw "Environment manifest is missing: $manifestPath" }
$m = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
$registrationPath = Join-Path $root 'data\registration\registration.json'
if (-not (Test-Path -LiteralPath $registrationPath -PathType Leaf)) { throw 'Project registration is missing after the setup registration stage.' }
$registration = Get-Content -LiteralPath $registrationPath -Raw | ConvertFrom-Json -ErrorAction Stop
$projectId = [string]$registration.project_id
$parsedProjectId = [Guid]::Empty
if ($registration.schema_version -ne 1 -or -not [Guid]::TryParse($projectId, [ref]$parsedProjectId) -or
    [IO.Path]::GetFullPath([string]$registration.project_location) -ne $root) {
    throw 'Project registration does not match this QuantVex project location.'
}

# Runtime selection must use the system identification result created earlier by setup.
$systemInfoPath = Join-Path $root 'data\registration\system_info.json'
if (-not (Test-Path -LiteralPath $systemInfoPath -PathType Leaf)) {
    throw "System information is missing. Run QuantVex setup first: $systemInfoPath"
}
try {
    $systemInfo = Get-Content -LiteralPath $systemInfoPath -Raw | ConvertFrom-Json -ErrorAction Stop
} catch {
    throw "System information is invalid JSON: $systemInfoPath"
}
if ($systemInfo.schema_version -ne 1 -or $systemInfo.status -ne 'success' -or
    $systemInfo.stage -ne 'system_detection' -or $null -eq $systemInfo.data) {
    throw 'System information is invalid or incomplete. Run QuantVex setup again.'
}
$key = [string]$systemInfo.data.platform
if ($systemInfo.data.os -ne 'windows' -or $key -notmatch '^windows-(x86_64|arm64)$') {
    throw "Windows bootstrap cannot prepare the detected platform: $key"
}
$platform = $m.uv.$key
if (-not $platform) { throw "No pinned uv build exists for $key." }

$toolsRoot = Join-Path $envRoot 'tools\uv'
$uvName = [string]$platform.executable
$uvPath = Join-Path $toolsRoot $uvName
$cacheRoot = Join-Path $envRoot 'packages\cache'
$pythonCacheRoot = Join-Path $envRoot 'packages\python-cache'
$downloadRoot = Join-Path $envRoot 'packages\downloads'
$tempRoot = Join-Path $envRoot 'temp'
$pythonRoot = Join-Path $envRoot 'python'
$venvRoot = Join-Path $envRoot '.venv'
$stateRoot = Join-Path $envRoot 'state'
$xdgRoot = Join-Path $envRoot 'xdg'
foreach ($p in @($toolsRoot,$cacheRoot,$pythonCacheRoot,$downloadRoot,$tempRoot,$pythonRoot,$stateRoot,$xdgRoot,(Join-Path $xdgRoot 'config'),(Join-Path $xdgRoot 'data'))) {
    New-Item -ItemType Directory -Force -Path $p | Out-Null
}

# All uv configuration, Python installs, caches, and temporary files stay inside this checkout.
$env:UV_CACHE_DIR = $cacheRoot
$env:UV_PYTHON_CACHE_DIR = $pythonCacheRoot
$env:UV_PYTHON_INSTALL_DIR = $pythonRoot
$env:UV_PYTHON_BIN_DIR = (Join-Path $toolsRoot 'python-bin')
$env:UV_PYTHON_INSTALL_BIN = '0'
$env:UV_PYTHON_INSTALL_REGISTRY = '0'
$env:UV_PYTHON_NO_REGISTRY = '1'
$env:UV_PYTHON_PREFERENCE = 'only-managed'
$env:UV_NO_CONFIG = '1'
$env:UV_NO_SYSTEM_CONFIG = '1'
$env:UV_NO_PROGRESS = '1'
$env:XDG_CACHE_HOME = $cacheRoot
$env:XDG_CONFIG_HOME = (Join-Path $xdgRoot 'config')
$env:XDG_DATA_HOME = (Join-Path $xdgRoot 'data')
$env:TEMP = $tempRoot
$env:TMP = $tempRoot
$env:TMPDIR = $tempRoot

function Get-Sha256([string]$Path) {
    $stream = [IO.File]::OpenRead($Path)
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        return ([BitConverter]::ToString($sha.ComputeHash($stream))).Replace('-', '').ToLowerInvariant()
    } finally {
        $sha.Dispose()
        $stream.Dispose()
    }
}
function Invoke-Native([string]$Executable, [string[]]$Arguments) {
    $oldPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $output = & $Executable @Arguments 2>&1; $code = $LASTEXITCODE }
    finally { $ErrorActionPreference = $oldPreference }
    if ($code -ne 0) { throw ("Command failed: " + $Executable + " " + ($Arguments -join ' ') + " :: " + ($output -join ' ')) }
    return $output
}
function ConvertTo-WindowsArgument([string]$Value) {
    if ($null -eq $Value -or $Value.Length -eq 0) { return '""' }
    $builder = New-Object System.Text.StringBuilder
    $slash = [string][char]92
    [void]$builder.Append([char]34)
    $slashes = 0
    foreach ($character in $Value.ToCharArray()) {
        if ([int]$character -eq 92) { $slashes++; continue }
        if ([int]$character -eq 34) {
            if ($slashes -gt 0) { [void]$builder.Append(($slash * (2 * $slashes))) }
            [void]$builder.Append($slash)
            [void]$builder.Append([char]34)
            $slashes = 0
            continue
        }
        if ($slashes -gt 0) { [void]$builder.Append(($slash * $slashes)); $slashes = 0 }
        [void]$builder.Append($character)
    }
    if ($slashes -gt 0) { [void]$builder.Append(($slash * (2 * $slashes))) }
    [void]$builder.Append([char]34)
    return $builder.ToString()
}

function Invoke-NativeWithSpinner([string]$RunningLabel, [string]$SuccessLabel, [string]$Executable, [string[]]$Arguments) {
    $process = New-Object System.Diagnostics.Process
    $startInfo = New-Object System.Diagnostics.ProcessStartInfo
    $startInfo.FileName = $Executable
    $startInfo.Arguments = (($Arguments | ForEach-Object { ConvertTo-WindowsArgument ([string]$_) }) -join ' ')
    $startInfo.WorkingDirectory = $root
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    $process.StartInfo = $startInfo
    $frames = @('|', '/', '-', '\')
    $frame = 0
    try {
        if (-not $process.Start()) { throw "Could not start process: $Executable" }
        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
        while (-not $process.HasExited) {
            $percent = ($frame % 4) * 25
            Write-Progress -Activity 'QuantVex' -Status ("{0} {1}" -f $frames[$frame % $frames.Count], $RunningLabel) -PercentComplete $percent
            $frame++
            Start-Sleep -Milliseconds 120
        }
        $process.WaitForExit()
        $exitCode = $process.ExitCode
        $stdoutText = $stdoutTask.Result
        $stderrText = $stderrTask.Result
        if ($exitCode -ne 0) {
            Write-Progress -Activity 'QuantVex' -Completed
            Write-Host ("✗ {0}" -f $RunningLabel) -ForegroundColor Red
            if (-not [string]::IsNullOrWhiteSpace($stdoutText)) { Write-Host $stdoutText.TrimEnd() }
            if (-not [string]::IsNullOrWhiteSpace($stderrText)) { Write-Host $stderrText.TrimEnd() }
            throw ("Command failed with exit code {0}: {1}" -f $exitCode, $RunningLabel)
        }
        Write-Progress -Activity 'QuantVex' -Completed
        Write-Host ("✓ {0}" -f $SuccessLabel) -ForegroundColor Green
    }
    finally {
        if ($process) { $process.Dispose() }
    }
}

function Test-Uv([string]$Path, [string]$Expected) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    try {
        $oldPreference = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        $out = & $Path --version 2>$null
        $code = $LASTEXITCODE
        $ErrorActionPreference = $oldPreference
        return ($code -eq 0 -and (($out | Select-Object -First 1).ToString().Trim() -like "uv $Expected*"))
    } catch { $ErrorActionPreference = 'Stop'; return $false }
}

if (-not (Test-Uv $uvPath ([string]$m.uv_version))) {
    $archive = Join-Path $downloadRoot ("uv-" + $m.uv_version + "-" + $key + ".zip")
    $stage = Join-Path $tempRoot ("uv-stage-" + [guid]::NewGuid().ToString('N'))
    $partial = "$archive.partial"
    try {
        if (Test-Path -LiteralPath $archive -PathType Leaf) {
            $cachedHash = (Get-Sha256 $archive)
            if ($cachedHash -ne ([string]$platform.sha256).ToLowerInvariant()) {
                Move-Item -LiteralPath $archive -Destination ($archive + '.invalid-' + (Get-Date -Format 'yyyyMMddHHmmss'))
            }
        }
        if (-not (Test-Path -LiteralPath $archive -PathType Leaf)) {
            # Suppress only Invoke-WebRequest's native progress record; keep QuantVex progress visible.
            $savedProgressPreference = $ProgressPreference
            try {
                $ProgressPreference = 'SilentlyContinue'
                Invoke-WebRequest -Uri ([string]$platform.url) -OutFile $partial
            } finally {
                $ProgressPreference = $savedProgressPreference
            }
            $actual = (Get-Sha256 $partial)
            if ($actual -ne ([string]$platform.sha256).ToLowerInvariant()) { throw "uv SHA-256 mismatch. Expected $($platform.sha256), received $actual." }
            Move-Item -LiteralPath $partial -Destination $archive
        }
        Expand-Archive -LiteralPath $archive -DestinationPath $stage -Force
        $candidate = Get-ChildItem -LiteralPath $stage -Filter $uvName -File -Recurse | Select-Object -First 1
        if (-not $candidate) { throw "The verified uv archive did not contain $uvName." }
        $stagedUv = Join-Path $toolsRoot 'uv.new.exe'
        Copy-Item -LiteralPath $candidate.FullName -Destination $stagedUv -Force
        if (-not (Test-Uv $stagedUv ([string]$m.uv_version))) { throw 'Staged uv failed its version check.' }
        if (Test-Path -LiteralPath $uvPath) { Move-Item -LiteralPath $uvPath -Destination ($uvPath + '.invalid-' + (Get-Date -Format 'yyyyMMddHHmmss')) }
        Move-Item -LiteralPath $stagedUv -Destination $uvPath
    } finally {
        if (Test-Path -LiteralPath $partial) { Remove-Item -LiteralPath $partial -Force }
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    }
}

$pythonVersion = [string]$m.python_version
$null = Invoke-NativeWithSpinner "Installing Python $pythonVersion..." "Python $pythonVersion installed" $uvPath @('python', 'install', $pythonVersion)
$pythonResult = Invoke-Native $uvPath @('python', 'find', $pythonVersion)
$pythonExe = ($pythonResult | Select-Object -Last 1).ToString().Trim()
if (-not (Test-Path -LiteralPath $pythonExe -PathType Leaf)) { throw "Managed Python executable was not found: $pythonExe" }
$actualPython = (Invoke-Native $pythonExe @('-c', 'import platform; print(platform.python_version())') | Select-Object -Last 1).ToString().Trim()
if ($actualPython -ne $pythonVersion) { throw "Managed Python version check failed. Expected $pythonVersion, got $actualPython." }

$lockPath = Join-Path $envRoot ([string]$m.dependency_lock)
if (-not (Test-Path -LiteralPath $lockPath -PathType Leaf)) { throw "Dependency lockfile is missing: $lockPath. No dependencies were changed." }
$venvPython = Join-Path $venvRoot 'Scripts\python.exe'
$venvValid = $false
$existingStatePath = Join-Path $stateRoot 'environment.json'
$stateMatchesProject = $false
if (Test-Path -LiteralPath $existingStatePath -PathType Leaf) {
    try {
        $existingState = Get-Content -LiteralPath $existingStatePath -Raw | ConvertFrom-Json -ErrorAction Stop
        $stateMatchesProject = ([string]$existingState.project_id -eq $projectId -and
            [string]$existingState.project_root -eq $root -and
            [string]$existingState.platform -eq $key)
    } catch { $stateMatchesProject = $false }
}
if ($stateMatchesProject -and (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
    try {
        $probe = Invoke-Native $venvPython @('-c', 'import sys,platform; print(platform.python_version()); print(sys.base_prefix)')
        $venvValid = (($probe[0].ToString().Trim() -eq $pythonVersion) -and ($probe[1].ToString().Trim().StartsWith($pythonRoot, [StringComparison]::OrdinalIgnoreCase)))
    } catch { $venvValid = $false }
}
if ($env:QV_FORCE_REBUILD_VENV -eq '1') { $venvValid = $false }
if (-not $venvValid) {
    if (Test-Path -LiteralPath $venvRoot) {
        $resolvedEnv = [IO.Path]::GetFullPath($envRoot).TrimEnd('\') + '\'
        $resolvedVenv = [IO.Path]::GetFullPath($venvRoot)
        if (-not $resolvedVenv.StartsWith($resolvedEnv, [StringComparison]::OrdinalIgnoreCase) -or (Split-Path -Leaf $resolvedVenv) -ne '.venv') { throw "Refusing to remove a path outside the project virtual environment: $resolvedVenv" }
        Remove-Item -LiteralPath $venvRoot -Recurse -Force
    }
    Invoke-NativeWithSpinner "Creating virtual environment..." "Virtual environment created" $uvPath @('venv', '--python', $pythonExe, $venvRoot)
}
if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) { throw 'The project virtual environment is incomplete.' }
Invoke-NativeWithSpinner "Installing dependencies..." "Dependencies installed" $uvPath @('pip', 'sync', '--python', $venvPython, $lockPath)

$lockInfo = Get-Item -LiteralPath $lockPath
$productVersionPath = Join-Path $root 'application\control_center\app\version.json'
$productVersion = [string](Get-Content -LiteralPath $productVersionPath -Raw | ConvertFrom-Json).version
$lockMtime = ([DateTimeOffset]$lockInfo.LastWriteTimeUtc).ToUnixTimeSeconds()
$state = [ordered]@{
    schema_version = 2
    project_id = $projectId
    product_version = $productVersion
    lockfile_size = [long]$lockInfo.Length
    lockfile_mtime = $lockMtime
    project_root = $root
    platform = $key
    python_version = $pythonVersion
    uv_version = [string]$m.uv_version
    venv = 'application/environment/.venv'
    lockfile = 'application/environment/' + [string]$m.dependency_lock
    verified_at_utc = [DateTime]::UtcNow.ToString('o')
}
$statePath = Join-Path $stateRoot 'environment.json'
$stateTemp = "$statePath.tmp"
$state | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $stateTemp -Encoding UTF8
Move-Item -LiteralPath $stateTemp -Destination $statePath -Force
