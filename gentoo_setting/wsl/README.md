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
  - Git/GPG/SSH, Doom Emacs, Rust, Python/uv/pixi, Bun, Java, Typst.
- Hardware/full-desktop packages remain masked:
  - kernel, firmware, GRUB, shim, nvidia-drivers, SDDM, and SonicDE;
  - the XLibre overlay is registered for parity and package metadata, but its
    server is not selected in world. WSLg supplies the display stack, while
    individual applications may still use Xwayland.
- Development additions from the active WSL config:
  - the mold package (enabled after a Clang ThinLTO link test), `bun-bin`,
    and the Rust binary toolchain;
  - clinfo, CUDA tooling, and thefuck are included in `world_packages.txt`.
- Kept package-level fixes:
  - `darts` uses GCC + C++14;
  - `doxygen` is forced `-clang`;
  - memory-heavy builds use the shared `lowjobs` environment.

Global ThinLTO is enabled and mold is the default linker, with the commented lld
line retained as a fallback. Sensitive packages use the existing compatibility
environments where required, and glibc
remains on GCC because its Clang mode is experimental.
`COMMON_FLAGS`, `CLANG_LTO_FLAGS` and `FORTRAN_LTO_FLAGS` are independent knobs;
GCC compatibility environments use their own LTO and language-standard flags.

## Apply

For the first import, start the distro as root (`wsl.exe -d Gentoo -u root`),
change to `gentoo_setting/wsl`, and run:

```bash
cp -a /etc/portage "/root/portage-backup-$(date +%Y%m%d-%H%M%S)"
cp -a portage/. /etc/portage/
```

The repository uses `example-user` as an anonymous public-template identity. Do not copy
that value over an existing machine blindly: keep the real local account only
in `/etc/wsl.conf`, or edit a private copy of `wsl.conf` before installing it.

Then:

```bash
eselect profile show
if [ -d /var/db/repos/gentoo ] && \
  ! git -C /var/db/repos/gentoo rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  mv /var/db/repos/gentoo "/var/db/repos/gentoo.rsync-backup-$(date +%Y%m%d-%H%M%S)"
fi
emerge --sync
xargs emerge -av --noreplace < world_packages.txt
emerge -avuDN @world
```

For a new public-template installation, create the anonymous default user before
restarting WSL if it does not exist:

```bash
useradd -m -s /bin/bash -G wheel,audio,video example-user
```

Set a local password with `passwd example-user` before relying on the repository's
password-requiring `doas` policy. Root remains reachable with
`wsl.exe -d Gentoo -u root`.

Do not install `x11-drivers/nvidia-drivers` in WSL. GPU access is provided by the Windows-side NVIDIA driver.
