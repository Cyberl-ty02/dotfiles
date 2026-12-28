[CmdletBinding()]
param(
    [switch]$Install,
    [switch]$SyncExtensions,
    [switch]$DryRun,
    [string]$DownloadDirectory
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repositoryRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$releaseVersion = "1.151.0.6"
$installerName = "RSCodeSystemSetup-x64-$releaseVersion.exe"
$installerUrl = "https://github.com/rokartur/rscode/releases/download/v$releaseVersion/$installerName"
$expectedInstallerSha256 = "EA2E7DCB8612DB01FDAD8DF9E87DA52155E7057E7518F4028B20E4E457D954AE"
$installDirectory = Join-Path $env:ProgramFiles "RSCode"
$executable = Join-Path $installDirectory "rscode.exe"
$cli = Join-Path $installDirectory "bin\rscode.cmd"

function Test-Administrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-InstalledRSCodeVersion {
    if (-not (Test-Path -LiteralPath $executable -PathType Leaf)) { return $null }
    return (Get-Item -LiteralPath $executable).VersionInfo.FileVersion
}

if ($SyncExtensions) {
    $syncScript = Join-Path $repositoryRoot "vscodium\sync-extensions.ps1"
    $arguments = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $syncScript,
        "-Editor", "RSCode")
    if (-not $DryRun) { $arguments += "-Apply" }
    & powershell.exe @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "RSCode extension synchronization failed with exit code $LASTEXITCODE."
    }
}

if (-not $Install) {
    if (-not $SyncExtensions) {
        $installedVersion = Get-InstalledRSCodeVersion
        [pscustomobject]@{
            Executable = if ($installedVersion) { $executable } else { $null }
            Version = $installedVersion
            Cli = if (Test-Path -LiteralPath $cli) { $cli } else { $null }
            ExtensionsManifest = if (Test-Path -LiteralPath (Join-Path $env:USERPROFILE ".rscode\extensions\extensions.json")) {
                Join-Path $env:USERPROFILE ".rscode\extensions\extensions.json"
            } else { $null }
        }
    }
    exit 0
}

$installedVersion = Get-InstalledRSCodeVersion
if ($installedVersion -eq $releaseVersion) {
    Write-Host "RSCode $releaseVersion is already installed at $installDirectory."
    exit 0
}
if ($DryRun) {
    Write-Host "Would install RSCode $releaseVersion from $installerUrl"
    Write-Host "Expected SHA-256: $expectedInstallerSha256"
    exit 0
}
if (-not (Test-Administrator)) {
    throw "RSCode system setup requires an elevated PowerShell session. Re-run with -Install from an administrator terminal."
}

if (-not $DownloadDirectory) {
    $DownloadDirectory = Join-Path $env:TEMP "RSCode-setup"
}
New-Item -ItemType Directory -Force -Path $DownloadDirectory | Out-Null
$installer = Join-Path $DownloadDirectory $installerName
if (-not (Test-Path -LiteralPath $installer -PathType Leaf)) {
    Invoke-WebRequest -Uri $installerUrl -OutFile $installer -UseBasicParsing
}
$actualSha256 = (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash
if ($actualSha256 -ne $expectedInstallerSha256) {
    throw "RSCode installer SHA-256 mismatch: $actualSha256"
}
$signature = Get-AuthenticodeSignature -LiteralPath $installer
if ($signature.Status -ne "Valid") {
    throw "RSCode installer Authenticode signature is not valid: $($signature.Status)"
}
$process = Start-Process -FilePath $installer -ArgumentList @("/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES") -Wait -PassThru
if ($process.ExitCode -ne 0) {
    throw "RSCode installer failed with exit code $($process.ExitCode)."
}
$installedVersion = Get-InstalledRSCodeVersion
if ($installedVersion -ne $releaseVersion) {
    throw "RSCode installation verification failed; found version $installedVersion."
}
Write-Host "RSCode $releaseVersion installed and verified."
