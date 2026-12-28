# Windows development settings

This directory is a self-contained chezmoi source for the Windows host. It
keeps portable text configuration in Git while leaving credentials, SSH keys,
shell history, browser data, extension state, and machine-specific caches
outside the repository.

The managed settings cover:

- Git identity through machine-local chezmoi data, plus portable Git defaults;
- WSL networking, Git Bash, Windows PowerShell 5.1, Windows Terminal, and Yazi;
- the shared cross-platform Doom-on-Neomacs configuration, Windows RSCode
  preferences, and the archived VSCodium fallback profile;
- domestic registries for Cargo, npm, pip, Pixi, and uv.

Chezmoi copies ordinary configuration into the user profile. The generated
PowerShell profile is rendered from the tracked source in this checkout. The Doom
framework and generated package state remain in Neomacs' native Windows default,
`%APPDATA%\.emacs.d`, while Doom's default `%APPDATA%\.config\doom` links to
the repository's shared
`dot_config\doom` directory.

## Deploy

From the repository root in Windows PowerShell 5.1:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\windows_setting\bootstrap.ps1
```

The default command installs chezmoi through an existing Scoop installation if
needed, applies configuration, and connects already-installed PowerShell and
Doom Emacs. It does not bulk-install applications. Git name and email are reused
from the current global Git configuration or requested once; they are written
only to chezmoi's local configuration.

Preview without changing managed files:

```powershell
.\windows_setting\bootstrap.ps1 -DryRun
```

Optional installation is explicit and split by purpose:

```powershell
# Portable command-line development baseline
.\windows_setting\bootstrap.ps1 -InstallCorePackages

# Extra tools useful only for some machines
.\windows_setting\bootstrap.ps1 -InstallOptionalPackages

# Git, Node.js/npm, Windows Terminal, and RSCode
.\windows_setting\bootstrap.ps1 -InstallWindowsApps

# Curated Windows RSCode extensions
.\windows_setting\bootstrap.ps1 -InstallEditorExtensions
```

Pass `-LegacyVSCodium` with `-InstallWindowsApps` or
`-InstallEditorExtensions` to restore the previous Windows VSCodium setup.
Windows VSCodium is retired; `-LegacyVSCodium` is the explicit emergency
reinstall path, and the ordinary bootstrap does not reinstall it.

The package lists and shared `../vscodium/` extension manifests are
intentionally conservative. Large local models, hardware utilities, game
tools, recovery media, and niche applications are not automatically reproduced.
Web development keeps npm from the winget-managed Node.js LTS package and pnpm
from Scoop. Bun and Yarn are intentionally omitted.

### Scoop uv persistence

Scoop 0.11.16 and later stores uv's cache, managed Python installations, and
installed tools under `~/scoop/persist/uv`. The Scoop manifest sets the
corresponding `UV_*` environment variables and may print a migration note after
an upgrade. The note requires action only when an older `%LOCALAPPDATA%\uv` or
`%APPDATA%\uv` directory contains runtime data from before the migration.

The managed `%APPDATA%\uv\uv.toml` in this source is still the documented
Windows user-configuration location and must remain there. It is configuration,
not runtime data, so it should not be moved into Scoop's persistence directory.
Use these commands to inspect the active locations after an upgrade:

```powershell
uv cache dir
uv python dir
uv tool dir
uv tool list
```

## UniGetUI integration

UniGetUI remains an optional inventory and recovery layer, not a chezmoi
dependency. Chezmoi owns portable text configuration; UniGetUI can retain the
complete installed-package inventory, per-package install options, ignored
updates, and its existing private cloud backup. Credentials stay in Windows
Credential Manager and are never exported into this repository.

The explicit adapter detects the capabilities of the installed UniGetUI build:

```powershell
.\windows_setting\integrations\unigetui.ps1 -Action Status
```

Portable settings reproduce the current manager choices without importing
window geometry, telemetry identifiers, operation history, local paths, cloud
authentication, or ignored-update state. Import them only on a new machine or
after exporting the current settings, because UniGetUI replaces existing
settings during import:

```powershell
.\windows_setting\integrations\unigetui.ps1 -Action ExportSettings `
    -Path "$HOME\Documents\UniGetUI-settings.json"
.\windows_setting\integrations\unigetui.ps1 -Action ImportPortableSettings
```

When a future/current installation provides the official `uniget.exe` console
launcher, the same adapter exposes local/cloud backup and bundle operations:

```powershell
.\windows_setting\integrations\unigetui.ps1 -Action CreateLocalBackup
.\windows_setting\integrations\unigetui.ps1 -Action ImportBundle `
    -Path "$HOME\Documents\machine.ubundle"
```

Add `-Install` to an import/restore command only when packages should actually
be installed. Builds without the console launcher can still open a bundle in
the GUI with `-Action OpenBundle -Path <file>` for review and manual install.

## Magpie and context-mode

Magpie discovers Codex through a `codex` command on `PATH`. The OpenAI ChatGPT
extension supplies the Codex executable inside its own extension directory, so
the repository deploys a small `.local\bin\codex.cmd` shim that selects the
newest installed extension at launch. After applying chezmoi, restart Magpie so
it rescans the agent command. Verify the result with:

```powershell
codex --version
context-mode doctor --agents codex
```

The Codex configuration and hooks remain managed by `context-mode setup
--agents codex`. Magpie can manage the native Codex plugin separately, but its
plugin setup should not be layered over the existing MCP and hook configuration
without first reviewing the generated diff.

User-level `context-mode` is managed with pnpm, matching Gentoo. Scoop supplies
`PNPM_HOME` and its global `bin` directory on the user PATH. Keep the existing
`.local\bin` directory on PATH as well so Codex is discoverable from other
programs. Install the CLI matching the installed Codex plugin and verify it
before removing any previous global installation. For the verified 2.2.25
baseline:

```powershell
scoop install pnpm
pnpm config --global set globalPackagesConfig.permissions.context-mode.skills true
pnpm add --global context-mode@2.2.25
context-mode setup --yes --agents codex
context-mode doctor --agents codex
```

The shared VSCodium settings use `node` for Code Runner JavaScript and
TypeScript and `pnpm` for `npm.packageManager`; `oven.bun-vscode` is excluded.
Use `vscodium/sync-extensions.ps1 -Apply` to synchronize the manifest. After
the new CLI passes doctor, retire the standalone Bun package with `scoop
uninstall bun`, remove its dedicated persisted data, caches and configuration
only after verifying no other tool needs them, and confirm `bun` and `bunx`
no longer resolve in a fresh session. Application-owned runtimes remain under
the respective application's management.

On 2026-12-27 the Windows host completed this migration using Node.js 26.15.1,
Scoop pnpm 12.31.0 and context-mode 2.2.25. The blog selects its pinned pnpm
12.30.1 inside the project. The Codex doctor and VSCodium extension-manifest
checks passed, along with the blog's frozen install, build and strict compiler
diagnostic regression. The old Bun CLI, user environment entries and editor
extension were removed.

On the audited host, the native `context-mode@context-mode` Codex plugin is
installed and its four hooks are trusted. `context-mode doctor --agents codex`
passes after each repair.

After the first deployment, normal synchronization is:

```powershell
git pull --ff-only
chezmoi apply
.\windows_setting\install_doom.ps1
```

## RSCode on Windows

Windows uses RSCode as the primary editor. VSCodium is retired on Windows and
retained only as an explicit emergency-reinstall fallback. The tracked
`private_dot_rscode/User/settings.json` is applied to
`%USERPROFILE%\.rscode\User\settings.json`; it keeps telemetry disabled and
does not contain machine-specific interpreter, history, or account paths. The
Windows VSCodium settings remain available only for that fallback profile.

The installer helper pins the official GitHub release and verifies both its
SHA-256 and Authenticode signature before invoking the system installer. Run
the install step from an elevated terminal; on an existing installation it
skips the download:

```powershell
.\windows_setting\install_rscode.ps1 -Install
```

Extension synchronization is preview-first and uses the shared RSCode/VSCodium
manifests through the `sync-extensions.ps1 -Editor RSCode` entry point. It
keeps the approved `nickcernis.github-cli-ui@0.4.0` PR client pinned, preserves
GitHub Actions and the other verified core extensions, and excludes the
Codium-only Naily ETS, Remote WSL, incompatible Remote SSH, and legacy
pull-request packages:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\vscodium\sync-extensions.ps1 -Editor RSCode
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\vscodium\sync-extensions.ps1 -Editor RSCode -Apply
```

`install_rscode.ps1` also accepts `-SyncExtensions` (and `-DryRun` for its
preview). The Codex shim searches RSCode's extension directory first, then the
VSCodium and VS Code directories, so Magpie keeps finding the native Codex CLI
without depending on a specific extension version.

GitHub CLI is installed by Scoop and is normally resolved through the user
`PATH` entries `%USERPROFILE%\.local\bin` and `%USERPROFILE%\scoop\shims`.
RSCode launched from Explorer inherits that user PATH rather than the PowerShell
profile PATH.

Historical compatibility note (retired 2026-12-28): during the VSCodium-to-RSCode
migration, the Scoop `gh.exe` and `gh.shim` pair was temporarily copied into
`%LOCALAPPDATA%\Microsoft\WindowsApps` because an Explorer-launched RSCode
window initially did not resolve the Scoop shims. After confirming in a fresh
Explorer context that `Get-Command gh` resolves to
`%USERPROFILE%\scoop\shims\gh.exe` with both bridge files absent, and verifying
`gh --version`, `gh auth status`, read-only `gh pr list`, and RSCode's
`gh pr list` command, the WindowsApps copies were retired. The private rollback
archive is `%USERPROFILE%\.rscode-gh-bridge-fallback-20261228` (outside Git,
with `SHA256SUMS.txt`, `restore.ps1`, and `README.txt`). Bootstrap does not
recreate the bridge; only run `restore.ps1` manually if `gh` becomes unavailable
in RSCode. Do not delete the WindowsApps directory, modify other app execution
aliases, or uninstall GitHub CLI.

For recovery, close RSCode before restoring the saved user data or extension
manifest. Keep local rollback archives outside Git; never copy credentials,
Secret Storage, history databases, or raw logs into the repository. Reapply the
tracked settings with `chezmoi apply` and run the extension sync after restoring.

Chezmoi's generated config records `windows_setting` as its source directory,
so the short `chezmoi apply` command works from any directory. Use
`chezmoi --no-pager diff` before applying when reviewing upstream changes; this
also avoids depending on a Unix pager such as `cat` on Windows.

## Lean 4 proof tooling

The Windows host uses Scoop's `elan` package for the official Lean theorem prover.
Install the version manager, add the toolchain pinned by the project, and confirm
the resolved binaries:

```powershell
scoop install elan
elan toolchain install leanprover/lean4:v4.37.1
elan default leanprover/lean4:v4.37.1
lean --version
lake --version
```

Scoop sets `ELAN_HOME` under the persisted `elan` application directory, so
Elan-managed toolchains stay outside the roaming user profile. Repositories that
contain a `lean-toolchain` file select their pinned version automatically; for the
Cyberl Blog proof gate run `pnpm run check:proofs`. Do not install the unrelated
`lean-cli` Scoop package, which is LeanCloud's deployment CLI rather than the Lean
theorem prover.

On 2026-12-28 this host installed Scoop `elan` 4.5.0 with
`leanprover/lean4:v4.37.1`; Lean 4.37.1, Lake 5.0.0 and the blog proof gate passed.

## PowerShell 5.1

`powershell/profile.ps1` provides PSReadLine history search, an optional
oh-my-posh prompt, UTF-8 native-tool I/O, Doom Emacs editor variables, proxy
helpers, and a few small development aliases. It deliberately does not require
PowerShell 7 or modify the execution policy. Chezmoi renders it into the sole
all-hosts profile at `Documents\WindowsPowerShell\profile.ps1`; this avoids
dot-sourcing a repository path that Windows may classify as remote under
`RemoteSigned`. Host-specific profiles are left unmanaged.

The proxy helpers default to `127.0.0.1:7890` and can be customized through
`PROXY_HOST`, `PROXY_HTTP_PORT`, and `PROXY_SOCKS_PORT`:

```powershell
proxy
Get-ProxyStatus
nproxy
```

## Doom on Neomacs

Install Neomacs with the official user installer. The installer does not add
its binary directory to PATH, so `install_doom.ps1` finds the standard
user-install location and adds that directory to the user PATH. GNU Emacs is
not a fallback. The official Doom framework checkout and generated package
state stay outside Git in `%APPDATA%\.emacs.d`. The shared private configuration
remains `../dot_config/doom` and is linked at deployment time, so Windows and
Gentoo consume the same reviewed files.

Install, repair, or resynchronize Doom with:

```powershell
.\windows_setting\install_doom.ps1
```

Use `-SkipSync` only when updating the link or origin offline. The installer
refuses to replace unrelated framework or private configuration directories;
`-BackupExisting` preserves them before proceeding. PowerShell and Git Bash use
small wrappers under `~/.local/bin`; Neomacs and Doom discover their native
default paths without shell-specific directory overrides. The wrappers clear
Git Bash's inherited `HOME` only for native Neomacs processes so both shells use
the same `%APPDATA%\.emacs.d` framework and `%APPDATA%\.config\doom` config.

Neomacs 0.0.22 remains a work in progress. Verify Doom's core editing, dashboard,
Evil, Corfu, Vertico, Magit, and configured language modules after each upgrade;
the installation does not claim compatibility for every native Emacs plugin,
optional module, input method, or future Neomacs release.

On this release, `doom doctor` reports the absence of native compilation and
fontconfig plus Doom's unsupported Windows symbolic-link probe, then exits 255.
The installer records that diagnostic as a warning; install, upgrade, and sync
errors still stop provisioning.

## Windows Terminal and Yazi

Windows Terminal customizations are intentionally additive. Chezmoi installs a
JSON fragment containing the portable Gruvbox theme and winget Git Bash profile,
then merges only the preferences in `terminal/preferences.json` into each
existing Terminal settings file. Generated Azure, Visual Studio, WSL, and other
machine-specific profiles remain local and are never copied into this repository.

Yazi overrides only its `edit` opener and calls the terminal Doom wrapper. It
uses an existing Emacs server when available and otherwise starts Doom in the
current terminal, while remaining independent of a specific Scoop version.

## Gentoo

The repository root is also a safe chezmoi source for Gentoo. Its root
`.chezmoiignore` restricts deployment to portable shell and Doom-related files,
leaving Portage, documentation, and Windows files as explicit
system-administration inputs rather than home-directory targets.
