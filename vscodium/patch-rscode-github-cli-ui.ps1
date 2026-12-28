[CmdletBinding()]
param(
    [switch]$Apply,
    [switch]$Revert,
    [string]$ExtensionDirectory
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$extensionId = "nickcernis.github-cli-ui"
$approvedVersion = "0.4.0"
if (-not $ExtensionDirectory) {
    $ExtensionDirectory = Join-Path $env:USERPROFILE ".rscode\extensions\$extensionId-$approvedVersion"
}

function Get-BytesHash([byte[]]$Bytes) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($algorithm.ComputeHash($Bytes)).Replace("-", "")
    } finally {
        $algorithm.Dispose()
    }
}

function Replace-Inline([string]$Text, [string]$From, [string]$To, [string]$Name) {
    $count = ([regex]::Matches($Text, [regex]::Escape($From))).Count
    if ($count -ne 1) {
        throw "Expected one patch target in $Name, found $count."
    }
    return $Text.Replace($From, $To)
}

$patches = @(
    [pscustomobject]@{
        RelativePath = "out\workspace.js"
        OriginalHash = "3BADD1B1A1BA13493FD3CB05798A851E0F4A8B1644E1D5268095925ACEA1C228"
        PatchedHash = "8AFC7CAD02A4E5CC3E46B52E77F3B92ED1D27ED939368C624B9FD2763490A1F6"
        From = @(
            "_d.rootUri) === null || _e === void 0 ? void 0 : _e.path;",
            "const candidateRepos = git.repositories.map((repo) => repo.rootUri.path);"
        )
        To = @(
            "_d.rootUri) === null || _e === void 0 ? void 0 : _e.fsPath;",
            "const candidateRepos = git.repositories.map((repo) => repo.rootUri.fsPath);"
        )
    },
    [pscustomobject]@{
        RelativePath = "out\pr\actions.js"
        OriginalHash = "F4EF926289161BEA2D5A63FA0350AD6411707082133444DECC579C1E21F7E45D"
        PatchedHash = "431CE0B51133F4DE4960248FFCF1644F1E389C44625FAA7C8DAFA73DD3441BA8"
        From = @(
            'cd "${root}" && gh pr list --json=number,title,headRefName,isDraft,author',
            'cd "${root}" && gh pr checkout ${number}',
            'cd "${root}" && gh pr create --web',
            'cd "${root}" && gh pr view ${number} --web'
        )
        To = @(
            'cd /d "${root}" && gh pr list --json=number,title,headRefName,isDraft,author',
            'cd /d "${root}" && gh pr checkout ${number}',
            'cd /d "${root}" && gh pr create --web',
            'cd /d "${root}" && gh pr view ${number} --web'
        )
    },
    [pscustomobject]@{
        RelativePath = "out\repo\actions.js"
        OriginalHash = "7BBD12417036727736E9C9AF225F4F6BA52B16D51584EF1B005C911B1793F2B1"
        PatchedHash = "5C408D5A27B46F0AD323B137D65BE302C03CAD42CB17397C01B6CCFC97A6A50F"
        From = @('cd "${root}" && gh repo view --web')
        To = @('cd /d "${root}" && gh repo view --web')
    }
)

if (-not (Test-Path -LiteralPath $ExtensionDirectory -PathType Container)) {
    if ($Apply -or $Revert) {
        throw "Extension directory not found: $ExtensionDirectory"
    }
    Write-Host "RSCode $extensionId $approvedVersion is not installed; the Windows path patch will be applied after installation."
    exit 0
}
$manifest = Get-Content -LiteralPath (Join-Path $ExtensionDirectory "package.json") -Raw -Encoding UTF8 |
    ConvertFrom-Json
if ($manifest.publisher -ne "NickCernis" -or $manifest.name -ne "github-cli-ui" -or
    $manifest.version -ne $approvedVersion) {
    throw "Unexpected extension identity/version in $ExtensionDirectory."
}

$states = @()
foreach ($patch in $patches) {
    $path = Join-Path $ExtensionDirectory $patch.RelativePath
    $bytes = [IO.File]::ReadAllBytes($path)
    $hash = Get-BytesHash $bytes
    if ($hash -eq $patch.OriginalHash) {
        $state = "original"
    } elseif ($hash -eq $patch.PatchedHash) {
        $state = "patched"
    } else {
        throw "Unrecognized content hash in $($patch.RelativePath): $hash"
    }
    $states += [pscustomobject]@{ Patch = $patch; Path = $path; State = $state }
}

if (-not $Apply -and -not $Revert) {
    foreach ($state in $states) {
        if ($state.State -eq "original") {
            Write-Host "Would patch RSCode extension: $($state.Patch.RelativePath)"
        }
    }
    if (@($states | Where-Object { $_.State -eq "original" }).Count -eq 0) {
        Write-Host "RSCode GitHub CLI UI Windows path patch is already applied."
    }
    exit 0
}

$utf8 = New-Object System.Text.UTF8Encoding($false)
foreach ($state in $states) {
    $patch = $state.Patch
    $expectedTarget = if ($Revert) { "original" } else { "patched" }
    if ($state.State -eq $expectedTarget) { continue }
    $text = [IO.File]::ReadAllText($state.Path, $utf8)
    $from = @(if ($Revert) { $patch.To } else { $patch.From })
    $to = @(if ($Revert) { $patch.From } else { $patch.To })
    for ($index = 0; $index -lt $from.Count; $index++) {
        $text = Replace-Inline $text $from[$index] $to[$index] $patch.RelativePath
    }
    $newBytes = $utf8.GetBytes($text)
    $expectedHash = if ($Revert) { $patch.OriginalHash } else { $patch.PatchedHash }
    $actualHash = Get-BytesHash $newBytes
    if ($actualHash -ne $expectedHash) {
        throw "Patched hash verification failed for $($patch.RelativePath): $actualHash"
    }
    [IO.File]::WriteAllBytes($state.Path, $newBytes)
    Write-Host "$(if ($Revert) { 'Reverted' } else { 'Patched' }): $($patch.RelativePath)"
}
