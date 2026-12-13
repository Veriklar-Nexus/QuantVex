param([Parameter(Mandatory)][string]$ProjectRoot)
$ErrorActionPreference = 'Stop'
$ProjectRoot = [IO.Path]::GetFullPath($ProjectRoot)
$registrationDirectory = Join-Path $ProjectRoot 'data\registration'
$systemInfoPath = Join-Path $registrationDirectory 'system_info.json'
$projectRegistrationPath = Join-Path $registrationDirectory 'registration.json'
$setupScript = Join-Path $ProjectRoot 'core\control_center\system\setup\setup.ps1'
$systemModule = Join-Path $ProjectRoot 'core\control_center\system\setup\system_detection\system_detection.psm1'
$validatorModule = Join-Path $ProjectRoot 'core\control_center\system\validation\validators.psm1'
$projectValidatorModule = Join-Path $ProjectRoot 'core\control_center\system\validation\validators.psm1'
foreach ($required in @($setupScript, $systemModule, $validatorModule)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
        Write-Error 'QuantVex project identity components are incomplete.'
        exit 2
    }
}
Import-Module $systemModule -Force
Import-Module $validatorModule -Force
function Test-QVCurrentIdentity {
    $detected = Get-QVSystemInfo -Context @{}
    if ($detected.status -ne 'success') { return $false }
    $data = $detected.data
    $systemValid = Test-QVSystemInfo -Path $systemInfoPath -CurrentOS $data.os -CurrentArchitecture $data.architecture -CurrentOSVersion $data.os_version -CurrentExecutionEnvironment $data.execution_environment
    $projectValid = Test-QVProjectRegistration -Path $projectRegistrationPath -ProjectRoot $ProjectRoot
    return ($systemValid -and $projectValid)
}
if (Test-QVCurrentIdentity) { exit 0 }
# Reuse the authoritative Setup detection and registration implementations,
# but do not modify the user's PATH during automatic identity recovery.
& powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $setupScript -IdentityOnly
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if (-not (Test-QVCurrentIdentity)) {
    Write-Error 'QuantVex could not verify this project identity after registration.'
    exit 2
}
exit 0