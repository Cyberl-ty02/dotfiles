[CmdletBinding()]
param(
    [ValidateSet('VSCodium', 'RSCode')]
    [string]$Editor = 'VSCodium',
    [switch]$Apply
)
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$isRSCode = $Editor -eq 'RSCode'
$commandName = if ($isRSCode) { 'rscode' } else { 'codium' }
$editorCommand = Get-Command "$commandName.cmd", "$commandName.exe", $commandName -ErrorAction SilentlyContinue |
    Select-Object -First 1
if (-not $editorCommand) { throw "$Editor CLI ($commandName) was not found." }

function Get-Manifest([string]$Name) {
    @(Get-Content -LiteralPath (Join-Path $PSScriptRoot $Name) |
        ForEach-Object { $_.Trim().ToLowerInvariant() } |
        Where-Object { $_ -and -not $_.StartsWith("#") })
}
function Invoke-Editor([string[]]$Arguments) {
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        $lines = @(& $editorCommand.Source @Arguments 2>&1)
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $previousPreference }
    [pscustomobject]@{ Code = $code; Lines = $lines }
}
function Get-Installed {
    $result = Invoke-Editor -Arguments @("--list-extensions")
    if ($result.Code -ne 0) { throw "Could not read the installed extension list." }
    @($result.Lines | ForEach-Object { ([string]$_).Trim().ToLowerInvariant() } |
        Where-Object { $_ -match '^[a-z0-9_-]+[.][a-z0-9_.-]+$' } | Sort-Object -Unique)
}
function Get-InstalledVersions {
    $result = Invoke-Editor -Arguments @("--list-extensions", "--show-versions")
    if ($result.Code -ne 0) { throw "Could not read installed extension versions." }
    $versions = @{}
    foreach ($line in $result.Lines) {
        if ([string]$line -match '^([a-z0-9_-]+[.][a-z0-9_.-]+)@([0-9][0-9A-Za-z.+-]*)$') {
            $versions[$Matches[1].ToLowerInvariant()] = $Matches[2]
        }
    }
    return $versions
}
$wantedCommon = @(Get-Manifest "extensions-common.txt")
$excluded = @((Get-Manifest "extensions-excluded.txt") +
    (Get-Manifest "extensions-linux.txt"))
$installSpecs = @{}
if ($isRSCode) {
    $replacements = @{
        'github.vscode-pull-request-github' = 'nickcernis.github-cli-ui'
    }
    $wantedCommon = @($wantedCommon | ForEach-Object {
        if ($replacements.ContainsKey($_)) { $replacements[$_] } else { $_ }
    })
    $rscodeExcluded = @(
        'github.vscode-pull-request-github'
        'nailyzero.vscode-naily-ets'
        'jeanp413.open-remote-ssh'
        'jeanp413.open-remote-wsl'
    )
    $excluded = @($excluded + $rscodeExcluded | Sort-Object -Unique)
    $installSpecs['nickcernis.github-cli-ui'] = 'nickcernis.github-cli-ui@0.4.0'
}
$wanted = @($wantedCommon +
    (Get-Manifest "extensions-windows.txt") | Where-Object {
        $excluded -notcontains $_
    } | Sort-Object -Unique)
if (@($wanted | Where-Object { $excluded -contains $_ }).Count) {
    throw "Conflicting desired and excluded extension IDs."
}
$installed = @(Get-Installed)
$installedVersions = if ($isRSCode) { Get-InstalledVersions } else { @{} }
$pending = @($excluded | Where-Object { $installed -contains $_ })
if ($Apply) {
    while ($pending.Count) {
        $previousCount = $pending.Count
        foreach ($id in $pending) {
            $installed = @(Get-Installed)
            if ($installed -notcontains $id) { continue }
            Write-Host "Removing replaced extension: $id"
            $result = Invoke-Editor -Arguments @("--uninstall-extension", $id)
            # Dependents may be removed later in this pass. Recheck only on progress.
        }
        $installed = @(Get-Installed)
        $pending = @($excluded | Where-Object { $installed -contains $_ })
        if ($pending.Count -eq $previousCount) {
            throw "Excluded extensions still have dependents: $($pending -join ', ')"
        }
    }
} else {
    foreach ($id in $pending) { Write-Host "Would remove replaced extension: $id" }
}
$installed = @(Get-Installed)
if ($isRSCode) { $installedVersions = Get-InstalledVersions }
foreach ($id in $wanted) {
    $installTarget = if ($installSpecs.ContainsKey($id)) { $installSpecs[$id] } else { $id }
    if ($installed -contains $id) {
        if ($installSpecs.ContainsKey($id)) {
            $pinnedVersion = ($installTarget -split '@', 2)[1]
            if ($installedVersions[$id] -ne $pinnedVersion) {
                if ($Apply) {
                    Write-Host "Pinning: $id to $pinnedVersion"
                    $result = Invoke-Editor -Arguments @(
                        "--install-extension", $installTarget, "--force",
                        "--do-not-include-pack-dependencies"
                    )
                    if ($result.Code -ne 0) { throw "Extension pin failed: $id" }
                } else {
                    Write-Host "Would pin: $id to $pinnedVersion"
                }
            }
        }
        continue
    }
    if ($Apply) {
        Write-Host "Installing: $id"
        $result = Invoke-Editor -Arguments @("--install-extension", $installTarget,
            "--do-not-include-pack-dependencies")
        if ($result.Code -ne 0) { throw "Extension install failed: $id" }
    } else { Write-Host "Would install: $id" }
}
if ($Apply) {
    $installed = @(Get-Installed)
    if (@($wanted | Where-Object { $installed -notcontains $_ }).Count -or
        @($excluded | Where-Object { $installed -contains $_ }).Count) {
        throw "Extension manifest verification failed."
    }
    if ($isRSCode) {
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File `
            (Join-Path $PSScriptRoot "patch-rscode-github-cli-ui.ps1") -Apply
        if ($LASTEXITCODE -ne 0) { throw "RSCode extension patch failed." }
    }
    Write-Host "Extension manifest verified. Restart existing editor windows normally if needed."
} else {
    if ($isRSCode) {
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File `
            (Join-Path $PSScriptRoot "patch-rscode-github-cli-ui.ps1")
        if ($LASTEXITCODE -ne 0) { throw "RSCode extension patch preview failed." }
    }
    Write-Host "Preview only. Run with -Apply to synchronize."
}
