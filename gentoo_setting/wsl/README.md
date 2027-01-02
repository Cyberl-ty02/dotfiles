# Gentoo WSL profile

Target:

- `default/linux/amd64/23.0/desktop`, Clang/LLVM preferred with GCC fallbacks, and OpenRC.
- Windows 11 remains the only real operating system.
- Gentoo inside WSL2 is a Linux development userland.
- No real kernel, GRUB, Secure Boot, SDDM, SonicDE/XLibre desktop stack,
  NetworkManager, or NVIDIA kernel module stack.
- Light WSLg support for individual GUI apps only.
- Multilib is **not forced**; the selected profile keeps the normal `ABI_X86="64"` default.

## Configuration Policy

- The `make.conf` baseline:
  - keeps portable `COMMON_FLAGS="-O2 -pipe"` instead of `-march=native`, with
    ThinLTO for Clang C/C++ and standard LTO for GCC Fortran;
  - keeps `-passwdqc video_cards_d3d12`;
  - keeps the amd64/23.0 binhost in `binrepos.conf/gentoo.conf`;
  - selects Clang/LLVM globally while retaining package-level GCC fallbacks;
  - does **not** force global `PYTHON_TARGETS`;
  - does **not** force `ABI_X86="64 32"`.
  - keeps Portage's stage3-compatible wget fetch defaults.
- The Gentoo repository uses the USTC Git mirror for shallow clones and routine
  incremental sync. CERNET is the first fallback, but some participating mirrors
  only provide Git dumb HTTP; enabling it also requires `sync-depth = 0` and a
  large full-history clone. The official Git mirror precedes TUNA so queued TUNA
  syncs cannot delay routine recovery. A fresh stage3 can bootstrap with rsync
  before Git is installed; optional overlays use Git after the base setup.
- Git sync verifies commit signatures with the packaged local Gentoo Release
  Key, keeps Portage's key refresh enabled to detect revocations, and rejects
  repository timestamps older than three days. The official binary package
  repository still verifies signatures, and package Manifest checks remain enabled.
- WSL remains CLI/dev focused:
  - Git/GPG/SSH, Doom Emacs, Rust, Python/uv/pixi, Java, Typst.
- Hardware/full-desktop packages remain masked:
  - kernel, firmware, GRUB, shim, nvidia-drivers, SDDM, and SonicDE;
  - the XLibre overlay is registered for parity and package metadata, but its
    server is not selected in world. WSLg supplies the display stack, while
    individual applications may still use Xwayland.
- Development additions from the active WSL config:
  - the Wild 0.11.0 package, imported from the shared versioned recipe patchset
    and built with LLD bootstrap, plus the Rust binary toolchain;
  - clinfo, CUDA tooling, and thefuck are included in `world_packages.txt`.
- Kept package-level fixes:
  - `darts` uses GCC + C++14;
  - `doxygen` is forced `-clang`;
  - memory-heavy builds use the shared `lowjobs` environment.

Global ThinLTO is enabled. The WSL target linker policy is `auto`／`wild`／`lld`,
managed by the shared `deploy-portage.py` and `configure-linker.py` entry points:
`auto` verifies Wild first and falls back only to verified LLD, while explicit
`wild` or `lld` stops on failure. The stage3 LLD toolchain is the bootstrap path;
Wild is installed after the base system and then selected by re-running `auto`.
mold is no longer an active WSL default; it is retained only as an explicit
recovery option and historical/offline recovery material.
`package.env/development` builds `=sys-devel/wild-0.11.0` with `linker-lld`;
`env/linker-lld-thin` is the explicit package-level fallback when a package
cannot link with Wild, preserving ThinLTO and the reviewed security flags.
Sensitive packages use the existing compatibility environments where required,
and glibc remains on GCC because its Clang mode is experimental.
`COMMON_FLAGS`, `CLANG_LTO_FLAGS` and `FORTRAN_LTO_FLAGS` are independent knobs;
GCC compatibility environments use their own LTO and language-standard flags.

The Wild recipe patchset stays under `gentoo_setting/pc/patchsets/wild-0.11.0/`
to avoid a second copy or overlay. WSL reuses it through the explicit shared
entry point:

```sh
python3 gentoo_setting/pc/scripts/restore-repository-patches.py --shared
python3 gentoo_setting/pc/scripts/restore-repository-patches.py --shared --apply
```

That path imports only the versioned Wild recipe and Manifest records, with the
same strict preflight, idempotence and upstream-takeover checks; it does not
apply PC-only patches. The recipe's 8 MiB non-executable stack fix is guarded by
`use elibc_musl`, so it does not apply to the WSL glibc build.

## Apply

For the first import, start the distro as root (`wsl.exe -d Gentoo -u root`).
Initialize the main tree, select `default/linux/amd64/23.0/desktop`, and install Git,
Clang, LLD and the matching LLVMgold with the stage4 settings. From this
repository root:

```sh
python3 gentoo_setting/scripts/deploy-portage.py wsl repos
python3 gentoo_setting/scripts/deploy-portage.py wsl repos --apply
LC_ALL=C.UTF-8 emerge --sync
python3 gentoo_setting/pc/scripts/restore-repository-patches.py --shared
python3 gentoo_setting/pc/scripts/restore-repository-patches.py --shared --apply
python3 gentoo_setting/scripts/deploy-portage.py wsl config
python3 gentoo_setting/scripts/deploy-portage.py wsl config --apply
emerge --pretend --verbose --update --deep --newuse @world
```

The helper checks the target profile, keeps the existing main tree sync method,
and backs up `/etc/portage` before writing. WSL has its own Portage policy and
receives no PC musl patches; only the shared Wild recipe is imported. The
default `auto` policy allows the first deployment to use LLD before Wild is
installed. After installing `sys-devel/wild`, preview and apply `auto` again:

```sh
emerge --ask sys-devel/wild
python3 gentoo_setting/scripts/configure-linker.py --profile wsl --policy auto --dry-run
python3 gentoo_setting/scripts/configure-linker.py --profile wsl --policy auto --apply
```

The same entry supports `--policy wild` and `--policy lld`, with transactional
backups, read-back probes and `--restore`. Use `xargs -a gentoo_setting/wsl/world_packages.txt emerge
--pretend --verbose --noreplace` to review the optional world selection, then
install the selected atoms with `emerge --ask`. Follow the
[WSL setup notes](https://kagaranakaki.top/posts/gentoo-wsl-migration-notes/gentoo-wsl-migration-notes/)
for the initial import sequence and the desktop/GPU boundaries.

The repository's `wsl.conf` uses `example-user` as a public-template identity.
Set the actual default account in the target's `/etc/wsl.conf`.

For a new public-template installation, create the anonymous default user before
restarting WSL if it does not exist:

```bash
useradd -m -s /bin/bash -G wheel,audio,video example-user
```

Set a local password with `passwd example-user`. The WSL role now follows the
same `sudo-rs` policy as the PC: install `app-admin/sudo-rs` with
`system-names -su -debug`, retain util-linux `su`, review `/etc/sudoers-rs`,
and place local rules in a root-owned `/etc/sudoers.d/20-local-policy`
(`0440`) before validating with `visudo -c -f /etc/sudoers-rs`. Do not deploy
the retired OpenDoas template or its historical no-password `reboot`, `shutdown`,
or `eix-sync` rules. This configuration has not yet been live-tested in WSL.
Root remains reachable with `wsl.exe -d Gentoo -u root`.

Do not install `x11-drivers/nvidia-drivers` in WSL. GPU access is provided by the Windows-side NVIDIA driver.

## Validation boundary

As of 2027-01-02, `verify.sh wsl`, the complete repository test suite and isolated
temporary-root linker previews pass. The temporary-root probes verified Wild,
LLD and the missing-Wild `auto -> lld` fallback. This is configuration
validation only: Gentoo WSL is not installed on the current PC, so the glibc
WSL runtime, package builds and Windows integration remain unvalidated.
