# QuantVex environment bootstrap for native Windows.
$ErrorActionPreference = 'Stop'
# Windows PowerShell 5.1 may otherwise negotiate an older TLS protocol.
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$themePath = Join-Path $root 'core\control_center\cli\terminal_theme.json'
$theme = $null
try { $theme = Get-Content -LiteralPath $themePath -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop } catch { }
$secondaryRgb = if ($theme.colors.secondary.rgb.Count -eq 3) { $theme.colors.secondary.rgb } else { @(28,124,79) }
$secondaryColor = [char]27 + ('[38;2;{0};{1};{2}m' -f $secondaryRgb[0],$secondaryRgb[1],$secondaryRgb[2])
$reset = [char]27 + '[0m'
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
            "Component: \essentials\runtime\bootstrap.ps1"
            "Error: $($record | Out-String)"
            "Stack: $($record.ScriptStackTrace)"
        ) | Set-Content -LiteralPath $logPath -Encoding UTF8
    } catch { }
    Write-Progress -Activity 'Preparing QuantVex environment' -Completed
    Write-Host "Sorry, there was an issue in \essentials\runtime\bootstrap.ps1." -ForegroundColor Red
    Write-Host "Detailed error information has been saved to the QuantVex setup log." -ForegroundColor DarkGray
    exit 1
}
$envRoot = Join-Path $root 'essentials\runtime'
$validationRoot = Join-Path $envRoot 'validation'
$runtimeValidatorModules = @(
    'tools\executable_version.psm1',
    'python\python_runtime.psm1',
    'python\virtual_environment.psm1',
    'environment\environment_state.psm1',
    'environment\dependency_sync.psm1'
)
foreach ($module in $runtimeValidatorModules) {
    $modulePath = Join-Path $validationRoot $module
    if (-not (Test-Path -LiteralPath $modulePath -PathType Leaf)) { throw "Required runtime validator is missing: $modulePath" }
    Import-Module $modulePath -Force
}
$systemValidatorModulePath = Join-Path $root 'core\control_center\system\validation\validators.psm1'
if (-not (Test-Path -LiteralPath $systemValidatorModulePath -PathType Leaf)) { throw 'QuantVex system validation module is missing.' }
Import-Module $systemValidatorModulePath -Force
$manifestPath = Join-Path $envRoot 'manifests\bootstrap_manifest.json'
if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) { throw "Environment manifest is missing: $manifestPath" }
$m = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
$registrationPath = Join-Path $root 'data\registration\registration.json'
if (-not (Test-Path -LiteralPath $registrationPath -PathType Leaf)) { throw 'Project registration is missing after the setup registration stage.' }
if (-not (Test-QVProjectRegistration -Path $registrationPath -ProjectRoot $root)) {
    throw 'Project registration is invalid or belongs to a different project location.'
}
$registration = Get-Content -LiteralPath $registrationPath -Raw | ConvertFrom-Json -ErrorAction Stop
$projectId = [string]$registration.project_id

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
$hostArchitecture = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString().ToLowerInvariant()
if ($hostArchitecture -eq 'x64') { $hostArchitecture = 'x86_64' }
if (-not (Test-QVSystemInfo -Path $systemInfoPath -CurrentOS 'windows' -CurrentArchitecture $hostArchitecture -CurrentOSVersion ([Environment]::OSVersion.Version.ToString()) -CurrentExecutionEnvironment 'native')) {
    throw 'Saved system information does not match the current Windows host. Run QuantVex setup again.'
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
$venvRoot = Join-Path $envRoot 'environment\.venv'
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
    $reset = [char]27 + '[0m'
    $frame = 0
    try {
        if (-not $process.Start()) { throw "Could not start process: $Executable" }
        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
        while (-not $process.HasExited) {
            if ($env:QV_BOOTSTRAP_BASE_ONLY -eq '1') {
                # Native runtime tools may repaint the terminal; reassert the configured theme line.
                [Console]::Write(("`r" + (" " * 60) + "`r" + $secondaryColor + 'Preparing runtime tools...' + $reset))
            } else {
                $glyph = $frames[$frame % $frames.Count]
                [Console]::Write(("{0}`r  {1} {2}{3}" -f $secondaryColor, $glyph, $RunningLabel, $reset))
                $frame++
            }
            Start-Sleep -Milliseconds 120
        }
        $process.WaitForExit()
        $exitCode = $process.ExitCode
        $stdoutText = $stdoutTask.Result
        $stderrText = $stderrTask.Result
        if ($exitCode -ne 0) {
            Write-Host ("✗ {0}" -f $RunningLabel) -ForegroundColor Red
            if (-not [string]::IsNullOrWhiteSpace($stdoutText)) { Write-Host $stdoutText.TrimEnd() }
            if (-not [string]::IsNullOrWhiteSpace($stderrText)) { Write-Host $stderrText.TrimEnd() }
            throw ("Command failed with exit code {0}: {1}" -f $exitCode, $RunningLabel)
        }
        [Console]::Write(("`r" + (" " * 60) + "`r{0}  {1} {2}{3}`r`n" -f $secondaryColor, [char]0x2713, $SuccessLabel, $reset))
    }
    finally {
        if ($process) { $process.Dispose() }
    }
}

if ($env:QV_BOOTSTRAP_BASE_ONLY -ne '1') { Write-Host 'Checking runtime tools...' }
if (-not (Test-QVExecutableVersion $uvPath ([string]$m.uv_version))) {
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
        if (-not (Test-QVExecutableVersion $stagedUv ([string]$m.uv_version))) { throw 'Staged uv failed its version check.' }
        if (Test-Path -LiteralPath $uvPath) { Move-Item -LiteralPath $uvPath -Destination ($uvPath + '.invalid-' + (Get-Date -Format 'yyyyMMddHHmmss')) }
        Move-Item -LiteralPath $stagedUv -Destination $uvPath
    } finally {
        if (Test-Path -LiteralPath $partial) { Remove-Item -LiteralPath $partial -Force }
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    }
}
if ($env:QV_BOOTSTRAP_BASE_ONLY -ne '1') { [Console]::WriteLine(($secondaryColor + '    ' + [char]0x2713 + ' Runtime tools are ready' + $reset)) }

$pythonVersion = [string]$m.python_version
[Console]::WriteLine(($secondaryColor + 'Checking Python ' + $pythonVersion + '...' + $reset))
$pythonExe = $null
try {
    $pythonResult = Invoke-Native $uvPath @('python', 'find', $pythonVersion)
    $candidatePython = ($pythonResult | Select-Object -Last 1).ToString().Trim()
    if (Test-QVPythonRuntime $candidatePython $pythonVersion) { $pythonExe = $candidatePython }
} catch { $pythonExe = $null }
if (-not $pythonExe) {
    $null = Invoke-NativeWithSpinner "Installing Python $pythonVersion..." "Python $pythonVersion is ready" $uvPath @('python', 'install', $pythonVersion)
    $pythonResult = Invoke-Native $uvPath @('python', 'find', $pythonVersion)
    $pythonExe = ($pythonResult | Select-Object -Last 1).ToString().Trim()
    if (-not (Test-QVPythonRuntime $pythonExe $pythonVersion)) { throw "Managed Python runtime validation failed for version $pythonVersion." }
} else {
    [Console]::WriteLine(($secondaryColor + '  ' + [char]0x2713 + ' Python ' + $pythonVersion + ' is ready' + $reset))
}

# Launcher recovery mode provisions only the pinned base interpreter. The
# Python control CLI then owns venv creation, dependency sync, and state.
if ($env:QV_BOOTSTRAP_BASE_ONLY -eq '1') {
    if (-not (Test-QVPythonRuntime $pythonExe $pythonVersion)) {
        throw 'Managed base Python failed its pinned-version startup probe.'
    }
    exit 0
}

$lockPath = Join-Path $envRoot ([string]$m.dependency_lock)
if (-not (Test-Path -LiteralPath $lockPath -PathType Leaf)) { throw "Dependency lockfile is missing: $lockPath. No dependencies were changed." }
$venvPython = Join-Path $venvRoot 'Scripts\python.exe'
$existingStatePath = Join-Path $stateRoot 'environment.json'
$stateMatchesProject = Test-QVEnvironmentStateIdentity -StatePath $existingStatePath -ProjectId $projectId -ProjectRoot $root -Platform $key
$venvValid = $stateMatchesProject -and (Test-QVVirtualEnvironment -PythonPath $venvPython -ExpectedVersion $pythonVersion -ManagedPythonRoot $pythonRoot)
if ($env:QV_FORCE_REBUILD_VENV -eq '1') { $venvValid = $false }
if (-not $venvValid) {
    if (Test-Path -LiteralPath $venvRoot) {
        $resolvedEnv = [IO.Path]::GetFullPath($envRoot).TrimEnd('\') + '\'
        $resolvedVenv = [IO.Path]::GetFullPath($venvRoot)
        if (-not $resolvedVenv.StartsWith($resolvedEnv, [StringComparison]::OrdinalIgnoreCase) -or (Split-Path -Leaf $resolvedVenv) -ne '.venv') { throw "Refusing to remove a path outside the project virtual environment: $resolvedVenv" }
        Remove-Item -LiteralPath $venvRoot -Recurse -Force
    }
    Invoke-NativeWithSpinner "Creating virtual environment..." "Virtual environment created" $uvPath @('venv', '--python', $pythonExe, $venvRoot)
} else {
    [Console]::WriteLine(($secondaryColor + [char]0x2713 + ' Virtual environment already ready' + $reset))
}
if (-not (Test-QVVirtualEnvironment -PythonPath $venvPython -ExpectedVersion $pythonVersion -ManagedPythonRoot $pythonRoot)) {
    throw 'The project virtual environment is incomplete or invalid.'
}
$dependencyPlan = Get-QVDependencySyncPlan -UvPath $uvPath -PythonPath $venvPython -LockPath $lockPath
if ($dependencyPlan.NeedsSync) {
    Invoke-NativeWithSpinner "Installing dependencies..." "Dependencies installed" $uvPath @('pip', 'sync', '--python', $venvPython, $lockPath)
} else {
    [Console]::WriteLine(($secondaryColor + [char]0x2713 + ' Dependencies already synchronized' + $reset))
}

$lockInfo = Get-Item -LiteralPath $lockPath
$productVersionPath = Join-Path $root 'core\control_center\app\version.json'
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
    venv = 'essentials/runtime/environment/.venv'
    lockfile = 'essentials/runtime/' + [string]$m.dependency_lock
    verified_at_utc = [DateTime]::UtcNow.ToString('o')
}
$statePath = Join-Path $stateRoot 'environment.json'
$stateTemp = "$statePath.tmp"
$state | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $stateTemp -Encoding UTF8
Move-Item -LiteralPath $stateTemp -Destination $statePath -Force
if (-not (Test-QVEnvironmentState -StatePath $statePath -ProjectId $projectId -ProjectRoot $root -Platform $key -ProductVersion $productVersion -PythonVersion $pythonVersion -UvVersion ([string]$m.uv_version) -LockPath $lockPath -ExpectedVenv 'essentials/runtime/environment/.venv' -ExpectedLockfile ('essentials/runtime/' + [string]$m.dependency_lock))) {
    throw 'The completed environment verification record did not pass validation.'
}
