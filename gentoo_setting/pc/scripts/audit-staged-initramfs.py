#!/usr/bin/env python3
"""Audit a staged initramfs before publishing it to an EFI system partition."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

MAGIC = b"~Module signature appended~\n"
MODULES = {
    "nvme": ("drivers/nvme/host/nvme.ko", "CONFIG_BLK_DEV_NVME"),
    "nvme_core": ("drivers/nvme/host/nvme-core.ko", "CONFIG_NVME_CORE"),
    "i915": ("drivers/gpu/drm/i915/i915.ko", "CONFIG_DRM_I915"),
    "iwlwifi": ("drivers/net/wireless/intel/iwlwifi/iwlwifi.ko",
                "CONFIG_IWLWIFI"),
    "iwlmvm": ("drivers/net/wireless/intel/iwlwifi/mvm/iwlmvm.ko",
               "CONFIG_IWLMVM"),
    "r8169": ("drivers/net/ethernet/realtek/r8169.ko", "CONFIG_R8169"),
    "nvidia": ("video/nvidia.ko", None),
    "nvidia_drm": ("video/nvidia-drm.ko", None),
    "nvidia_modeset": ("video/nvidia-modeset.ko", None),
    "nvidia_peermem": ("video/nvidia-peermem.ko", None),
    "nvidia_uvm": ("video/nvidia-uvm.ko", None),
}
REQUIRED_CONFIG = (
    "CONFIG_BTRFS_FS=y",
    "CONFIG_LTO_CLANG_THIN=y",
    "CONFIG_MODULE_SIG_FORCE=y",
    "CONFIG_FW_LOADER_COMPRESS_ZSTD=y",
)


def require(value: object, message: str) -> None:
    if not value:
        raise RuntimeError(message)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(*arguments: str, binary: bool = False) -> bytes | str:
    result = subprocess.run(arguments, check=True, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    return result.stdout if binary else result.stdout.decode(errors="replace")


def audit(kernel: str, boot: Path) -> dict[str, object]:
    image = boot / f"initramfs-{kernel}.img"
    module_root = Path("/lib/modules") / kernel
    config_path = boot / f"config-{kernel}"
    require(os.geteuid() == 0, "root is required")
    require(image.is_file() and not image.is_symlink(), "initramfs is missing")
    require(config_path.is_file() and not config_path.is_symlink(),
            "kernel config is missing")
    config = config_path.read_text()

    listing = run("lsinitrd", str(image)).splitlines()
    raw_entries = {
        fields[-1] for line in listing
        if (fields := line.split()) and "/" in fields[-1]
    }
    paths = {"/" + entry.lstrip("/"): entry.lstrip("/")
             for entry in raw_entries}
    entries = sorted(paths)
    selected: dict[str, dict[str, object]] = {}
    built_in: list[str] = []
    for label, (suffix, config_name) in MODULES.items():
        if config_name:
            module_line = config_name + "=m"
            builtin_line = config_name + "=y"
            if builtin_line in config:
                built_in.append(label)
                continue
            require(module_line in config,
                    f"{label} is enabled neither built-in nor as a module")
        matches = [entry for entry in entries
                   if paths[entry].endswith(suffix)]
        require(len(matches) == 1,
                f"expected one {label} module in initramfs, got {matches}")
        entry = matches[0]
        payload = run("lsinitrd", str(image), entry, binary=True)
        installed = (module_root / suffix if config_name is None
                     else module_root / "kernel" / suffix)
        require(installed.is_file() and not installed.is_symlink(),
                f"installed {label} module is missing")
        require(payload == installed.read_bytes(),
                f"initramfs {label} module differs from installed module")
        require(payload.endswith(MAGIC),
                f"initramfs {label} module has no signature trailer")
        selected[label] = {
            "path": entry,
            "sha256": sha256(payload),
            "signed": True,
        }

    forbidden = [entry for entry in entries
                 if entry.endswith("/btusb.ko") or entry.endswith("/btintel.ko")]
    require(not forbidden,
            f"real-root Bluetooth modules unexpectedly included: {forbidden}")

    firmware = [entry for entry in entries
                if entry.startswith(("/usr/lib/firmware/", "/lib/firmware/"))]
    require(any("iwlwifi-" in entry and ".ucode" in entry for entry in firmware),
            "Intel Wi-Fi firmware is missing")
    require(any("nvidia/" in entry for entry in firmware),
            "NVIDIA firmware is missing")
    require(any(Path(entry).suffix in (".zst", ".xz") for entry in firmware),
            "compressed firmware payload is missing")

    for setting in REQUIRED_CONFIG:
        require(setting in config, f"kernel config is missing {setting}")

    image_payload = image.read_bytes()
    return {
        "boot_published": False,
        "initramfs_bytes": len(image_payload),
        "initramfs_sha256": sha256(image_payload),
        "entries": len(entries),
        "firmware_files": len(firmware),
        "modules": selected,
        "built_in_modules": built_in,
        "bluetooth_modules_in_initramfs": False,
        "config_checks": list(REQUIRED_CONFIG),
    }


def write_report(path: Path, report: dict[str, object], owner: int) -> None:
    temporary = path.with_name("." + path.name + ".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n")
    temporary.chmod(0o600)
    os.chown(temporary, owner, owner)
    temporary.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kernel", required=True)
    parser.add_argument("--boot-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--owner", type=int, default=1000)
    options = parser.parse_args()
    report = audit(options.kernel, options.boot_dir.resolve())
    text = json.dumps(report, indent=2)
    if options.output:
        write_report(options.output.resolve(), report, options.owner)
    print(text)


if __name__ == "__main__":
    main()
