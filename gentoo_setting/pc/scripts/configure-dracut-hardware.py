#!/usr/bin/env python3
"""Generate a reviewable dracut policy from currently bound PCI drivers."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import tempfile


IGNORED_DRIVERS = {
    "0000",
    "btusb",
    "i801_smbus",
    "intel-lpss",
    "intel-spi",
    "intel_vsec",
    "mei_me",
    "pcieport",
    "proc_thermal_pci",
    "snd_hda_intel",
}
MODULE_NAMES = {
    "ahci": "ahci",
    "amdgpu": "amdgpu",
    "atlantic": "atlantic",
    "e1000e": "e1000e",
    "i915": "i915",
    "igb": "igb",
    "igc": "igc",
    "iwlwifi": "iwlwifi",
    "mpt3sas": "mpt3sas",
    "mt7921e": "mt7921e",
    "mt7922": "mt7922",
    "nvme": "nvme",
    "nvidia": "nvidia",
    "radeon": "radeon",
    "r8169": "r8169",
    "rtw88_8822ce": "rtw88_8822ce",
    "rtw89_8852be": "rtw89_8852be",
    "thunderbolt": "thunderbolt",
    "virtio-pci": "virtio_pci",
    "xe": "xe",
    "xhci_hcd": "xhci_pci",
}
MODULE_DEPENDENCIES = {
    "iwlwifi": {"iwlmvm"},
    "nvme": {"nvme_core"},
    "nvidia": {
        "nvidia_drm",
        "nvidia_modeset",
        "nvidia_peermem",
        "nvidia_uvm",
    },
}


def bound_drivers() -> set[str]:
    drivers: set[str] = set()
    for link in Path("/sys/bus/pci/devices").glob("*/driver"):
        if link.is_symlink():
            drivers.add(Path(os.readlink(link)).name)
    return drivers


def modules_for(drivers: set[str]) -> tuple[set[str], set[str]]:
    modules: set[str] = set()
    ignored: set[str] = set()
    for driver in drivers:
        if driver in IGNORED_DRIVERS:
            ignored.add(driver)
        elif driver in MODULE_NAMES:
            modules.add(MODULE_NAMES[driver])
        else:
            ignored.add(driver)
    if not modules:
        raise RuntimeError("no supported early-boot drivers are currently bound")
    for module in tuple(modules):
        modules.update(MODULE_DEPENDENCIES.get(module, set()))
    return modules, ignored


def render(modules: set[str]) -> str:
    names = " ".join(sorted(modules))
    return f"""# 由 configure-dracut-hardware.py 根据当前 PCI 驱动生成。
# 更换存储、显卡、无线网卡或以太网设备后重新生成并审核。
# linux-firmware 仍作为系统级全量固件保留；dracut 只收录这些驱动
# 实际需要的固件，不把全部厂商固件塞入每个 initramfs。
hostonly="yes"
hostonly_mode="sloppy"
hostonly_cmdline="no"
early_microcode="yes"
add_drivers+=" {names} "
# USB 蓝牙在切换到真实根后由 OpenRC udev 加载，以便使用完整的 Zstd 固件；
# 此策略不提供 initramfs 内的蓝牙键鼠，解锁根分区时使用内置或有线输入。
omit_drivers+=" nouveau btusb btintel "
"""


def write_atomic(destination: Path, content: str) -> None:
    descriptor, temporary = tempfile.mkstemp(
        dir=destination.parent, prefix="." + destination.name + ".")
    try:
        with os.fdopen(descriptor, "w") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output", type=Path,
        default=Path(__file__).resolve().parent.parent /
        "dracut.conf.d/50-musl-migration.conf")
    parser.add_argument("--apply", action="store_true")
    options = parser.parse_args()
    if os.uname().machine != "x86_64":
        raise SystemExit(
            f"{os.uname().machine}: create and test an architecture-specific "
            "kernel profile before using this x86_64 PC policy")
    drivers = bound_drivers()
    modules, ignored = modules_for(drivers)
    content = render(modules)
    if options.apply:
        write_atomic(options.output.resolve(), content)
        print(f"DRACUT_POLICY_APPLIED {options.output.resolve()}")
    else:
        print(content, end="")
    print("DETECTED_MODULES " + " ".join(sorted(modules)))
    print("IGNORED_DRIVERS " + " ".join(sorted(ignored)))


if __name__ == "__main__":
    main()
