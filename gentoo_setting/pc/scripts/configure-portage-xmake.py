#!/usr/bin/env python3
"""Preview, deploy or remove the PC's optional Portage xmake forwarding policy."""
import argparse
import hashlib
import os
from pathlib import Path
import sys

MARKER = "# Managed by configure-portage-xmake.py\n"
POLICY = MARKER + """*/* xmake-bridge
dev-build/make xmake-original
dev-build/xmake xmake-original
sys-apps/portage xmake-original
sys-boot/* xmake-original
sys-kernel/* xmake-original
x11-drivers/nvidia-drivers xmake-original
"""
KERNEL_POLICY = POLICY.replace(
    "sys-kernel/* xmake-original\n",
    "sys-kernel/* xmake-original\nsys-kernel/xanmod-kernel xmake-bridge\n",
)
# Accept only the exact previously deployed executor files when upgrading.
OLD_DRIVER_SHA256 = "2bfc8fdd332291a549d29c00195795c0507ee171620b11192f14f539f6909ca6"
OLD_BACKEND_SHA256 = "fe3ed28572186f4e5b85ea29c7aaceeddd5e48c5a127f3295ce8d499ffb3af70"
ENABLED = MARKER + 'MAKE="/usr/local/libexec/portage-xmake/make"\nXMAKE_PORTAGE_BRIDGE="yes"\n'
DISABLED = MARKER + 'MAKE="make"\nXMAKE_PORTAGE_BRIDGE="no"\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path("/"))
    ap.add_argument("--apply", action="store_true", help="write after all preflight checks")
    ap.add_argument("--remove", action="store_true", help="remove only managed policy files")
    kernel = ap.add_mutually_exclusive_group()
    kernel.add_argument("--kernel", action="store_true", help="opt in XanMod to the experimental bridge")
    kernel.add_argument("--no-kernel", action="store_true", help="restore the original XanMod entry")
    args = ap.parse_args()
    root = args.root.resolve()
    base = Path(__file__).resolve().parent.parent
    runtime = base / "patchsets/xmake-trybuild/runtime"
    lib = root / "usr/local/libexec/portage-xmake"
    selector = root / "etc/portage/package.env/40-xmake-bridge"
    kernel_enabled = args.kernel or (
        not args.no_kernel and selector.is_file() and not selector.is_symlink()
        and selector.read_bytes() == KERNEL_POLICY.encode()
    )
    policy = KERNEL_POLICY if kernel_enabled else POLICY
    entries = {
        root / "etc/portage/bashrc": ((runtime / "portage.bashrc").read_bytes(), 0o644),
        selector: (policy.encode(), 0o644),
        root / "etc/portage/env/xmake-bridge": (ENABLED.encode(), 0o644),
        root / "etc/portage/env/xmake-original": (DISABLED.encode(), 0o644),
        lib / "backend.lua": ((runtime / "backend.lua").read_bytes(), 0o644),
        lib / "make": ((runtime / "driver").read_bytes(), 0o755),
        lib / "ninja": ((runtime / "driver").read_bytes(), 0o755),
    }
    previous_digests = {
        lib / "make": OLD_DRIVER_SHA256,
        lib / "ninja": OLD_DRIVER_SHA256,
        lib / "backend.lua": OLD_BACKEND_SHA256,
    }
    for path, (content, _) in entries.items():
        if path.is_symlink():
            ap.error(f"Refuse symlink target: {path}")
        if path.exists():
            actual = path.read_bytes()
            known_policy = path == selector and actual in (POLICY.encode(), KERNEL_POLICY.encode())
            known_executor = hashlib.sha256(actual).hexdigest() == previous_digests.get(path)
            if actual != content and not known_policy and not known_executor:
                ap.error(f"Existing file differs; review before changing: {path}")
    for path in entries:
        temp = path.with_name(path.name + ".xmake-new")
        if temp.exists() or temp.is_symlink():
            ap.error(f"Unexpected temporary path: {temp}")
    print(("Remove" if args.remove else "Deploy") + f" {len(entries)} managed files")
    if not args.remove:
        print("XanMod xmake forwarding:", "experimental opt-in" if kernel_enabled else "original Kbuild entry")
    if not args.apply:
        print("Preview only; add --apply to write.")
        return
    if root == Path("/") and os.geteuid() != 0:
        ap.error("Applying to the running system requires root")
    if root == Path("/"):
        for process in Path("/proc").iterdir():
            if not process.name.isdigit():
                continue
            try:
                argv = (process / "cmdline").read_bytes().split(b"\0")
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                continue
            if any(Path(os.fsdecode(arg)).name in {"emerge", "ebuild"}
                   for arg in argv[:2]):
                ap.error("A Portage writer is active; wait before changing executors")
    # Executors and envs must exist before the package.env selector becomes active.
    ordered = [p for p in entries if p != selector] + [selector]
    if args.remove:
        ordered = [selector] + [p for p in entries if p != selector]
    for path in ordered:
        content, mode = entries[path]
        if args.remove:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(path.name + ".xmake-new")
            if temp.exists() or temp.is_symlink():
                ap.error(f"Unexpected temporary path: {temp}")
            temp.write_bytes(content)
            temp.chmod(mode)
            temp.replace(path)
    print("Applied. GNU Make/Ninja remain installed; no package was built or merged.")


if __name__ == "__main__":
    main()
