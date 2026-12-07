[CmdletBinding()]
param(
    [switch]$BackupExisting,
    [switch]$SkipSync,
    [switch]$Upgrade
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repositoryRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$configSource = (Resolve-Path -LiteralPath (Join-Path $repositoryRoot "dot_config\doom")).Path
$emacsDirectory = Join-Path $env:APPDATA ".emacs.d"
$legacyEmacsDirectories = @(
    (Join-Path $env:LOCALAPPDATA ".emacs.d"),
    (Join-Path $env:USERPROFILE ".emacs.d")
)
$doomConfigParent = Join-Path $env:APPDATA ".config"
$doomConfig = Join-Path $doomConfigParent "doom"
$legacyDoomConfig = Join-Path $env:LOCALAPPDATA ".config\doom"
$officialRemote = "https://github.com/doomemacs/core"

function Move-Aside {
    param([Parameter(Mandatory = $true)][string]$Path)

    $backup = "$Path.backup-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    Move-Item -LiteralPath $Path -Destination $backup
    Write-Host "Existing path moved to $backup"
}

function Test-EmptyDirectory {
    param([Parameter(Mandatory = $true)][string]$Path)

    if (-not (Test-Path -LiteralPath $Path -PathType Container)) { return $false }
    return -not (Get-ChildItem -LiteralPath $Path -Force | Select-Object -First 1)
}

function Invoke-NativeCommand {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string[]]$ArgumentList
    )

    & $FilePath @ArgumentList
    if ($LASTEXITCODE -ne 0) {
        throw "$FilePath failed with exit code $LASTEXITCODE."
    }
}

foreach ($required in @("config.el", "custom.el", "init.el", "packages.el", "README.md")) {
    if (-not (Test-Path -LiteralPath (Join-Path $configSource $required) -PathType Leaf)) {
        throw "The shared Doom configuration is incomplete: $configSource"
    }
}

$git = (Get-Command git.exe -CommandType Application -ErrorAction Stop).Source

# The official user installer does not currently add its bin directory to PATH.
# Resolve the installed binary from PATH, the documented installer location, or
# the user uninstall registration instead of accepting an arbitrary GNU Emacs.
$neomacsCandidates = @()
$neomacsCommand = Get-Command neomacs.exe -CommandType Application -ErrorAction SilentlyContinue |
    Select-Object -First 1
if ($neomacsCommand) {
    $neomacsCandidates += $neomacsCommand.Source
}
$neomacsCandidates += Join-Path $env:LOCALAPPDATA "Programs\NEO Emacs\bin\neomacs.exe"
$neomacsUninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\NEO Emacs (User)"
if (Test-Path -LiteralPath $neomacsUninstallKey) {
    $neomacsInstallLocation = (Get-ItemProperty -LiteralPath $neomacsUninstallKey).InstallLocation
    if ($neomacsInstallLocation) {
        $neomacsCandidates += Join-Path $neomacsInstallLocation "bin\neomacs.exe"
    }
}
$neomacs = $neomacsCandidates |
    Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } |
    Select-Object -First 1
if (-not $neomacs) {
    throw "Neomacs is missing. Install it with the official Windows user installer first."
}
$neomacs = (Resolve-Path -LiteralPath $neomacs).Path
$neomacsVersion = (& $neomacs --version | Out-String)
if ($LASTEXITCODE -ne 0 -or $neomacsVersion -notmatch "(?m)^Neomacs\s+") {
    throw "The resolved editor is not Neomacs: $neomacs"
}

# Keep the direct binary available in new shells without shadowing it with a
# compatibility name for GNU Emacs.
$neomacsBin = Split-Path -Parent $neomacs
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$userPathEntries = @($userPath -split ";" | Where-Object { $_ })
if (-not ($userPathEntries | Where-Object { $_.TrimEnd("\") -ieq $neomacsBin.TrimEnd("\") })) {
    $newUserPath = (@($neomacsBin) + $userPathEntries) -join ";"
    [Environment]::SetEnvironmentVariable("Path", $newUserPath, "User")
    Write-Host "Added Neomacs to the user PATH: $neomacsBin"
}
if (-not (($env:PATH -split ";") | Where-Object { $_.TrimEnd("\") -ieq $neomacsBin.TrimEnd("\") })) {
    $env:PATH = "$neomacsBin;$env:PATH"
}
$env:EMACS = $neomacs
$frameworkMigrated = $false
$userBin = Join-Path $env:USERPROFILE ".local\bin"
if ((Test-Path -LiteralPath $userBin) -and -not (($env:PATH -split ";") -contains $userBin)) {
    $env:PATH = "$userBin;$env:PATH"
}

# Native Windows Neomacs keeps compatibility with Emacs' %APPDATA%\.emacs.d
# default when HOME is unset. Reuse that upstream layout and migrate a
# recognized older checkout instead of carrying an EMACSDIR override in every
# shell and launcher.
if (Test-EmptyDirectory -Path $emacsDirectory) {
    Remove-Item -LiteralPath $emacsDirectory -Force
}

if (-not (Test-Path -LiteralPath $emacsDirectory)) {
    $migrationCandidates = @($legacyEmacsDirectories | Where-Object {
        Test-Path -LiteralPath (Join-Path $_ ".git") -PathType Container
    })
    if ($migrationCandidates.Count -gt 1) {
        throw "Multiple legacy Doom checkouts were found: $($migrationCandidates -join ', ')"
    }
    if ($migrationCandidates.Count -eq 1) {
        Move-Item -LiteralPath $migrationCandidates[0] -Destination $emacsDirectory
        $frameworkMigrated = $true
        Write-Host "Moved the Doom framework to Emacs' default directory: $emacsDirectory"
    }
}

if (-not (Test-Path -LiteralPath (Join-Path $emacsDirectory ".git") -PathType Container)) {
    if (Test-Path -LiteralPath $emacsDirectory) {
        if ($BackupExisting) {
            Move-Aside -Path $emacsDirectory
        } else {
            throw "The Emacs destination exists but is not a Git checkout: $emacsDirectory"
        }
    }
}

if ($frameworkMigrated) {
    $generatedState = Join-Path $emacsDirectory ".local"
    if (Test-Path -LiteralPath $generatedState) {
        Remove-Item -LiteralPath $generatedState -Recurse -Force
        Write-Host "Removed path-dependent generated state; Doom will rebuild it."
    }
}

if (-not (Test-Path -LiteralPath (Join-Path $emacsDirectory ".git") -PathType Container)) {
    Invoke-NativeCommand -FilePath $git -ArgumentList @(
        "clone", "--depth", "1", $officialRemote, $emacsDirectory
    )
}

$remote = (& $git -C $emacsDirectory remote get-url origin).Trim()
if ($LASTEXITCODE -ne 0) { throw "Unable to read the Doom origin remote." }
switch -Regex ($remote) {
    '^https://github\.com/doomemacs/(core|doomemacs)(\.git)?$' {
        Invoke-NativeCommand -FilePath $git -ArgumentList @(
            "-C", $emacsDirectory, "remote", "set-url", "origin", $officialRemote
        )
    }
    '^git@github\.com:doomemacs/(core|doomemacs)(\.git)?$' {
        Invoke-NativeCommand -FilePath $git -ArgumentList @(
            "-C", $emacsDirectory, "remote", "set-url", "origin", $officialRemote
        )
    }
    default {
        throw "The existing Doom checkout uses an unrecognized origin: $remote"
    }
}

if (-not (Test-Path -LiteralPath $doomConfigParent -PathType Container)) {
    New-Item -ItemType Directory -Path $doomConfigParent -Force | Out-Null
}

$configLinked = $false
if (Test-Path -LiteralPath $doomConfig) {
    $existing = Get-Item -LiteralPath $doomConfig -Force
    $isReparsePoint = ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0
    $target = if ($isReparsePoint -and $existing.Target) {
        [IO.Path]::GetFullPath([string]@($existing.Target)[0])
    }
    if ($target -and $target.TrimEnd("\") -ieq $configSource.TrimEnd("\")) {
        $configLinked = $true
    } elseif ($BackupExisting) {
        Move-Aside -Path $doomConfig
    } else {
        throw "The Doom config destination already exists: $doomConfig"
    }
}

if (-not $configLinked) {
    New-Item -ItemType Junction -Path $doomConfig -Target $configSource | Out-Null
    Write-Host "Linked $doomConfig -> $configSource"
}

# Remove only the obsolete junction created by an earlier Windows layout. A
# real directory, or a link to any other source, is deliberately preserved.
if (Test-Path -LiteralPath $legacyDoomConfig) {
    $legacyConfig = Get-Item -LiteralPath $legacyDoomConfig -Force
    $legacyIsLink = ($legacyConfig.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0
    $legacyTarget = if ($legacyIsLink -and $legacyConfig.Target) {
        [IO.Path]::GetFullPath([string]@($legacyConfig.Target)[0])
    }
    if ($legacyTarget -and $legacyTarget.TrimEnd("\") -ieq $configSource.TrimEnd("\")) {
        [IO.Directory]::Delete($legacyDoomConfig)
        Write-Host "Removed obsolete Doom config junction: $legacyDoomConfig"
    }
}

# Doom's complete module suite is a tracked submodule in current core.
# Follow the recorded commit, not an independently updated module branch.
if (Test-Path -LiteralPath (Join-Path $emacsDirectory ".gitmodules") -PathType Leaf) {
    Invoke-NativeCommand -FilePath $git -ArgumentList @(
        "-C", $emacsDirectory, "submodule", "update", "--init", "--depth", "1"
    )
}

$doom = Join-Path $emacsDirectory "bin\doom.ps1"
if (-not (Test-Path -LiteralPath $doom -PathType Leaf)) {
    throw "Doom's PowerShell launcher is missing: $doom"
}
$doomLisp = Join-Path $emacsDirectory "bin\doom"
if (-not (Test-Path -LiteralPath $doomLisp -PathType Leaf)) {
    throw "Doom's CLI entry point is missing: $doomLisp"
}

# Doom's PowerShell shim does not propagate a normal Neomacs exit code. Run its
# Lisp entry point directly so installation failures cannot be reported as
# success merely because the wrapping PowerShell process exited cleanly.
function Invoke-DoomCommand {
    param(
        [Parameter(Mandatory = $true)][string[]]$ArgumentList,
        [int[]]$AllowedExitCodes = @()
    )

    $invocationArguments = @(
        "-q", "--no-site-file", "--batch",
        "--eval", "(setq warning-inhibit-types '((files missing-lexbind-cookie)))",
        "--load", $doomLisp, "--", "--no-color"
    ) + $ArgumentList
    $environmentNames = @(
        "EMACSDIR", "__DOOMSH", "__DOOMPID", "__DOOMSTEP", "__DOOMGEOM"
    )
    $previousEnvironment = @{}
    foreach ($name in $environmentNames) {
        $previousEnvironment[$name] = [Environment]::GetEnvironmentVariable(
            $name, "Process"
        )
    }
    $geometry = "120x40"
    try {
        $windowSize = (Get-Host).UI.RawUI.WindowSize
        if ($windowSize.Width -gt 0 -and $windowSize.Height -gt 0) {
            $geometry = "$($windowSize.Width)x$($windowSize.Height)"
        }
    } catch {}
    try {
        [Environment]::SetEnvironmentVariable("EMACSDIR", $emacsDirectory, "Process")
        [Environment]::SetEnvironmentVariable("__DOOMSH", "ps1", "Process")
        [Environment]::SetEnvironmentVariable("__DOOMPID", [string]$PID, "Process")
        [Environment]::SetEnvironmentVariable("__DOOMSTEP", "0", "Process")
        [Environment]::SetEnvironmentVariable("__DOOMGEOM", $geometry, "Process")
        & $neomacs @invocationArguments
        $exitCode = $LASTEXITCODE
        if ($exitCode -ne 0 -and $AllowedExitCodes -notcontains $exitCode) {
            throw "Doom command '$($ArgumentList -join ' ')' failed with exit code $exitCode."
        }
    } finally {
        foreach ($name in $environmentNames) {
            [Environment]::SetEnvironmentVariable(
                $name, $previousEnvironment[$name], "Process"
            )
        }
    }
}

$straightBootstrap = Join-Path $emacsDirectory ".local\straight\repos\straight.el\straight.el"

if (-not (Test-Path -LiteralPath $straightBootstrap -PathType Leaf)) {
    $incompleteStraight = Split-Path -Parent $straightBootstrap
    if (Test-Path -LiteralPath $incompleteStraight) {
        Remove-Item -LiteralPath $incompleteStraight -Recurse -Force
    }
    $null = Invoke-DoomCommand -ArgumentList @(
        "install", "--no-config", "--env", "--force"
    )
}

if ($Upgrade) {
    $null = Invoke-DoomCommand -ArgumentList @("upgrade")
}
if (-not $SkipSync) {
    $null = Invoke-DoomCommand -ArgumentList @("sync", "--env")
}
Invoke-DoomCommand -ArgumentList @("doctor") -AllowedExitCodes @(255)
$doctorExitCode = $LASTEXITCODE
if ($doctorExitCode -ne 0) {
    Write-Warning "Doom doctor reported Neomacs compatibility diagnostics (exit $doctorExitCode)."
}

if (-not (Test-Path -LiteralPath $straightBootstrap -PathType Leaf)) {
    throw "Doom's package manager was not installed: $straightBootstrap"
}

Invoke-NativeCommand -FilePath $neomacs -ArgumentList @(
    "--batch", "--eval",
    "(princ (expand-file-name user-emacs-directory))"
)
Invoke-NativeCommand -FilePath $neomacs -ArgumentList @(
    "--batch", "--load", (Join-Path $emacsDirectory "early-init.el"),
    "--eval", "(unless (and (featurep (quote doom)) (boundp (quote doom-user-dir))) (kill-emacs 1))"
)
Write-Host "Doom on Neomacs is ready: editor=$neomacs; framework=$emacsDirectory; config=$doomConfig"
